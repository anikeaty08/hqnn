from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.core.deps import Db, User_, require_project
from app.core.errors import NotFound
from app.workflow import store
from app.workflow.steps import IDS, TITLES

router = APIRouter(tags=["workflow"])


def _view(run) -> dict:
    s = run.state or {}
    return {"id": str(run.id), "status": run.status, "stopping": run.stop_requested, "started_at": run.created_at.isoformat(),
            "steps": [{"id": i, "title": TITLES[i], **(s.get("steps", {}).get(i) or {"status": "pending", "note": None})} for i in IDS]}


@router.get("/projects/{project_id}/workflow")
async def latest(project_id: uuid.UUID, user: User_, db: Db) -> dict:
    """The newest workflow run of the project, step by step (the Path card shows it live)."""
    await require_project(db, user.id, project_id, "viewer")
    run = await store.latest(project_id)
    return {"run": _view(run) if run else None}


@router.post("/workflow/{run_id}/stop")
async def stop(run_id: uuid.UUID, user: User_) -> dict:
    """Ask a running workflow to stop after the step it is on."""
    if not await store.request_stop(run_id, user.id):
        raise NotFound("no running workflow with that id")
    return {"stopping": True}
