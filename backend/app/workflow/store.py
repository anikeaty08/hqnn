"""Saving and reading a run."""

from __future__ import annotations

import copy
import uuid
from datetime import timedelta

from sqlalchemy import select

from app.core.db import session_scope
from app.models.base import utcnow
from app.models.workflow import WorkflowRun

STALE_AFTER = timedelta(seconds=90)


async def create(project_id: uuid.UUID, user_id: uuid.UUID, session_id: uuid.UUID | None, state: dict) -> uuid.UUID:
    async with session_scope() as db:
        run = WorkflowRun(project_id=project_id, user_id=user_id, session_id=session_id, state=state, status="running", beat=utcnow(), stop_requested=False)
        db.add(run)
        await db.flush()
        return run.id


async def save(run_id: uuid.UUID, state: dict, status: str | None = None) -> None:
    async with session_scope() as db:
        run = (await db.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))).scalar_one()
        run.state = copy.deepcopy(state)  # a new object, so the JSON column notices the change
        run.beat = utcnow()
        if status:
            run.status = status


async def touch(run_id: uuid.UUID) -> None:
    from sqlalchemy import update

    async with session_scope() as db:
        await db.execute(update(WorkflowRun).where(WorkflowRun.id == run_id).values(beat=utcnow()))


async def stop_requested(run_id: uuid.UUID) -> bool:
    async with session_scope() as db:
        return bool((await db.execute(select(WorkflowRun.stop_requested).where(WorkflowRun.id == run_id))).scalar_one_or_none())


async def request_stop(run_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    async with session_scope() as db:
        run = (await db.execute(select(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.user_id == user_id))).scalar_one_or_none()
        if run is None or run.status != "running":
            return False
        run.stop_requested = True
        return True


async def stale_runs() -> list[WorkflowRun]:
    """Runs marked running whose server went away (a deploy): they are started again where they stopped."""
    async with session_scope() as db:
        rows = (await db.execute(select(WorkflowRun).where(WorkflowRun.status == "running", WorkflowRun.beat < utcnow() - STALE_AFTER))).scalars().all()
        for r in rows:
            db.expunge(r)
        return list(rows)


async def claim(run_id: uuid.UUID) -> bool:
    """Take a stale run: only one API task wins (the beat moves forward in the same statement)."""
    from sqlalchemy import update

    async with session_scope() as db:
        res = await db.execute(update(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.status == "running", WorkflowRun.beat < utcnow() - STALE_AFTER).values(beat=utcnow()))
        return bool(res.rowcount)


async def latest(project_id: uuid.UUID) -> WorkflowRun | None:
    async with session_scope() as db:
        run = (await db.execute(select(WorkflowRun).where(WorkflowRun.project_id == project_id).order_by(WorkflowRun.created_at.desc()).limit(1))).scalar_one_or_none()
        if run is not None:
            db.expunge(run)
        return run
