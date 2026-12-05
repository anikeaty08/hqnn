"""JobService: create, query, cancel, retry (docs/design/jobs.md).

Create inserts the row and sends the SQS message *after* the commit, with an idempotency key so a
double-click makes one job. A reaper re-sends messages for jobs that were committed but never
queued (the API crashed between the commit and the send)."""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.clients.queue import get_queue
from app.config import get_settings
from app.core.db import session_scope
from app.core.errors import Conflict, Invalid, NotFound, QuotaExceeded
from app.models.base import as_utc, utcnow
from app.models.jobs import HEAVY_KINDS, JOB_KINDS, Job
from app.realtime.events import emit
from app.services import audit

TERMINAL = ("succeeded", "failed", "cancelled")
log = logging.getLogger(__name__)

# Rough per-kind cost model for the estimate shown before any job is confirmed (cents).
COST_MODEL = {
    "batch_screen": lambda p: max(1, int(p.get("n_molecules", 1) * 0.02)),
    "validation": lambda p: 0,
    "generation": lambda p: 40 + int(p.get("count", 100) * 0.05) * int(p.get("rounds", 5)),
    "docking": lambda p: 25 + int(p.get("n_ligands", 1)) * 5,
    "render": lambda p: 60,
    "training": lambda p: 30 + int(p.get("epochs", 60)) * int(p.get("members", 1)) // 4,
    "sweep": lambda p: 30 * int(p.get("n_runs", 1)),
    "report": lambda p: 5,
    "retrosynthesis": lambda p: 15,
    "agent_run": lambda p: 0,  # its steps carry the cost
    "purge": lambda p: 0,
}


def estimate_cents(kind: str, payload: dict) -> int:
    if kind not in COST_MODEL:
        from app.core.errors import Invalid

        raise Invalid(f"unknown job kind: {kind}")
    return int(COST_MODEL[kind](payload))


def queue_for(kind: str) -> str:
    if kind == "retrosynthesis":
        return "retro"
    return "heavy" if kind in HEAVY_KINDS else "cpu"


class JobService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(
        self, user_id: uuid.UUID, kind: str, payload: dict, project_id: uuid.UUID | None = None,
        idempotency_key: str | None = None, defer_send: bool = False,
    ) -> Job:
        """Returns the new job — or the existing one for a repeated idempotency key."""
        if kind not in JOB_KINDS:
            raise Invalid(f"unknown job kind {kind!r}")
        if idempotency_key:
            existing = (await self.db.execute(select(Job).where(Job.owner_id == user_id, Job.idempotency_key == idempotency_key))).scalar_one_or_none()
            if existing:
                return existing
        await self.check_quota(user_id, kind, payload)
        job = Job(owner_id=user_id, project_id=project_id, kind=kind, queue=queue_for(kind), payload=payload,
                  idempotency_key=idempotency_key, est_cents=estimate_cents(kind, payload))  # fmt: skip
        self.db.add(job)
        try:
            async with self.db.begin_nested():  # a savepoint: losing the race must not discard the caller's transaction
                await self.db.flush()
        except IntegrityError:  # lost the race with a concurrent identical request
            if not idempotency_key:
                raise
            if job in self.db:  # the failed savepoint may already have dropped it
                self.db.expunge(job)
            return (await self.db.execute(select(Job).where(Job.owner_id == user_id, Job.idempotency_key == idempotency_key))).scalar_one()
        await audit.record(self.db, user_id, "job", job.id, "create", after={"kind": kind, "queue": job.queue})
        if not defer_send:
            await self.enqueue_after_commit(job)
        return job

    async def enqueue_after_commit(self, job: Job) -> None:
        """Send once the transaction commits, so a worker never sees a message for a row that does
        not exist yet. A successful send is marked on the row; `requeue_unsent` recovers jobs left
        undispatched if this process exits between commit and send."""
        from sqlalchemy import event

        job_id, body, queue = job.id, {"job_id": str(job.id), "kind": job.kind}, job.queue

        def _send(_session) -> None:
            import asyncio

            async def send_and_mark() -> None:
                try:
                    await get_queue().send(queue, body)
                except Exception:
                    log.exception("could not enqueue job %s on %s; recovery loop will retry", job_id, queue)
                    return
                try:
                    async with session_scope() as db:
                        await db.execute(
                            update(Job)
                            .where(Job.id == job_id, Job.status == "queued", Job.dispatched_at.is_(None))
                            .values(dispatched_at=utcnow())
                        )
                except Exception:
                    # The queue send may have succeeded. A duplicate is safe because claims are atomic.
                    log.exception("job %s was sent to %s but dispatch marking failed", job_id, queue)

            asyncio.get_running_loop().create_task(send_and_mark())

        event.listen(self.db.sync_session, "after_commit", _send, once=True)

    async def check_quota(self, user_id: uuid.UUID, kind: str, payload: dict) -> None:
        """Per-user concurrency (one user cannot occupy every worker) and daily paid-work limits."""
        s = get_settings()
        # A sweep fans out many runs by design, so only the daily cap applies to its children.
        if kind != "agent_run" and not payload.get("sweep_id"):
            running = (await self.db.execute(
                select(func.count()).select_from(Job).where(Job.owner_id == user_id, Job.status.in_(("queued", "running")),
                                                            Job.kind != "agent_run"))).scalar_one()  # fmt: skip
            if running >= s.per_user_concurrent_jobs:
                raise QuotaExceeded(f"you already have {running} jobs queued or running (limit {s.per_user_concurrent_jobs})")
        if kind in ("training", "docking", "render", "sweep"):
            day = utcnow() - timedelta(days=1)
            spent = (await self.db.execute(
                select(func.coalesce(func.sum(Job.est_cents), 0)).where(Job.owner_id == user_id, Job.queue == "heavy", Job.created_at >= day))).scalar_one()  # fmt: skip
            if spent + estimate_cents(kind, payload) > s.daily_gpu_minutes_cap * 10:
                raise QuotaExceeded("daily limit for GPU work reached; try again tomorrow")
        if payload.get("backend") == "real_hardware":
            shots = int(payload.get("shots", 0))
            day = utcnow() - timedelta(days=1)
            recent = (await self.db.execute(
                select(Job.payload).where(Job.owner_id == user_id, Job.created_at >= day, Job.status != "cancelled"))).scalars().all()  # fmt: skip
            used = sum(int(p.get("shots", 0) or 0) for p in recent if isinstance(p, dict) and p.get("backend") == "real_hardware")
            if used + shots > s.daily_quantum_shots_cap:
                raise QuotaExceeded(f"{shots} shots plus {used} already used in the last 24h exceeds the daily quantum hardware limit of {s.daily_quantum_shots_cap}")

    async def get(self, user_id: uuid.UUID, job_id: uuid.UUID) -> Job:
        job = (await self.db.execute(select(Job).where(Job.id == job_id))).scalar_one_or_none()
        if job is None or not await self._can_see(user_id, job):
            raise NotFound("job not found")
        return job

    async def _can_see(self, user_id: uuid.UUID, job: Job) -> bool:
        if job.owner_id == user_id:
            return True
        if job.project_id:
            from app.core.deps import get_role

            return await get_role(self.db, user_id, job.project_id) is not None
        return False

    async def list(self, user_id: uuid.UUID, project_id: uuid.UUID | None = None, status: str | None = None, limit: int = 50) -> list[Job]:
        q = select(Job).where(Job.owner_id == user_id).order_by(Job.created_at.desc()).limit(min(limit, 200))
        if project_id:
            q = q.where(Job.project_id == project_id)
        if status:
            q = q.where(Job.status == status)
        return list((await self.db.execute(q)).scalars())

    async def cancel(self, user_id: uuid.UUID, job_id: uuid.UUID) -> Job:
        """Sets status; the worker checks it between chunks and stops cleanly, keeping what it made.
        Cancelling a Discovery run also cancels the job its current step started."""
        job = (await self.db.execute(select(Job).where(Job.id == job_id, Job.owner_id == user_id))).scalar_one_or_none()
        if job is None:
            raise NotFound("job not found")
        if job.status in TERMINAL:
            return job
        job.status, job.finished_at = "cancelled", utcnow()
        if job.kind == "validation":
            from app.services.uploads import mark_validation_failed

            await mark_validation_failed(self.db, job.id)
        await audit.record(self.db, user_id, "job", job.id, "cancel")
        await emit(self.db, user_id, "job.done", {"job_id": str(job.id), "status": "cancelled"}, job.id)
        if job.kind == "agent_run":
            from app.models.ai import AgentRun, AgentStep

            run = (await self.db.execute(select(AgentRun).where(AgentRun.job_id == job.id))).scalar_one_or_none()
            if run:
                for (child,) in (await self.db.execute(select(AgentStep.child_job_id).where(
                        AgentStep.agent_run_id == run.id, AgentStep.child_job_id.is_not(None)))).all():  # fmt: skip
                    await self.cancel(user_id, child)
        return job

    async def retry(self, user_id: uuid.UUID, job_id: uuid.UUID) -> Job:
        """The Retry button on a failed job: a fresh attempt budget, same payload."""
        job = await self.get(user_id, job_id)
        if job.owner_id != user_id:
            raise NotFound("job not found")
        if job.status not in ("failed", "cancelled"):
            raise Conflict("only failed or cancelled jobs can be retried")
        if job.status == "cancelled" and job.heartbeat_at is not None and as_utc(job.heartbeat_at) > utcnow() - timedelta(seconds=90):
            raise Conflict("the job is still stopping on its worker; retry in a moment")  # cancelled but not yet wound down
        job.status, job.attempts, job.error, job.finished_at, job.progress_pct = "queued", 0, None, None, 0.0
        job.started_at, job.heartbeat_at, job.dispatched_at = None, None, None
        await audit.record(self.db, user_id, "job", job.id, "retry")
        await self.enqueue_after_commit(job)
        return job

    async def requeue_unsent(
        self,
        older_than: timedelta = timedelta(minutes=5),
        queue_name: str | None = None,
    ) -> int:
        """Reaper: a job committed but never picked up (API died before the send) is sent again.
        Safe because a worker's claim is idempotent. Only rows never successfully dispatched are
        selected, so long queue wait times do not generate duplicate jobs. Row locks coordinate
        multiple API replicas and queue workers."""
        cutoff = utcnow() - older_than
        s_max = get_settings().max_attempts
        never_dispatched = and_(Job.status == "queued", Job.created_at < cutoff, Job.dispatched_at.is_(None))
        crashed_worker = and_(
            Job.status == "running",
            or_(Job.heartbeat_at.is_(None), Job.heartbeat_at < cutoff),
            or_(Job.dispatched_at.is_(None), Job.dispatched_at < cutoff),
        )
        query = select(Job).where(or_(never_dispatched, crashed_worker)).with_for_update(skip_locked=True)
        if queue_name is not None:
            query = query.where(Job.queue == queue_name)
        stale = list((await self.db.execute(query)).scalars().all())
        poison = [j for j in stale if j.status == "running" and j.attempts >= s_max]
        for j in poison:  # its worker keeps dying: fail it instead of re-sending forever
            j.status, j.finished_at, j.error = "failed", utcnow(), f"worker died {j.attempts} times while running this job; giving up"
            if j.kind == "validation":
                from app.services.uploads import mark_validation_failed

                await mark_validation_failed(self.db, j.id)
            await audit.record(self.db, None, "job", j.id, "finish:failed", actor_kind="system")
            await emit(self.db, j.owner_id, "job.done", {"job_id": str(j.id), "status": "failed", "error": j.error}, j.id)
            from app.jobs.runner import wake_parent_step

            await wake_parent_step(self.db, j, "failed")
        stale = [j for j in stale if j not in poison]
        for j in stale:
            await get_queue().send(j.queue, {"job_id": str(j.id), "kind": j.kind})
            j.dispatched_at = utcnow()
        return len(stale)


async def set_progress(db: AsyncSession, job: Job, pct: float, extra: dict | None = None) -> None:
    job.progress_pct = max(0.0, min(100.0, pct))
    await emit(db, job.owner_id, "job.progress", {"job_id": str(job.id), "pct": job.progress_pct, **(extra or {})}, job.id)


_ = update
