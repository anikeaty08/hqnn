"""The worker's job runner (docs/design/jobs.md, backend-architecture diagram).

    receive message → claim once → pick handler by kind → run in chunks (progress + NOTIFY,
    checkpoint, cancel check, heartbeat) → finish → delete message

A duplicate delivery is harmless: the claim is `UPDATE … WHERE status='queued'` (or a *stale*
running row, i.e. a crashed worker), and if no row changes the message is just dropped."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import traceback
import uuid
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update

from app.clients.queue import Message, Queue
from app.clients.storage import Storage, get_storage
from app.config import get_settings
from app.core.errors import AppError, Upstream
from app.core.db import session_scope
from app.models.base import as_utc, utcnow
from app.models.jobs import Job
from app.models.support import Notification
from app.realtime.events import emit
from app.services import audit

log = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 20
STALE_AFTER = timedelta(seconds=90)  # a hung worker stops heartbeating; its job becomes claimable
VISIBILITY = 120


class JobCancelled(Exception):
    """Raised by a handler (via `ctx.raise_if_cancelled`) so it unwinds cleanly, keeping what it made."""


class JobParked(Exception):
    """A long-lived job (a Discovery run) waiting on a child job or an approval. It holds no worker:
    the message is deleted and whatever finishes the wait re-queues it."""


class JobContext:
    """What a handler gets: the job, storage, and the chunk-boundary helpers."""

    def __init__(self, job_id: uuid.UUID, owner_id: uuid.UUID, kind: str, payload: dict, project_id: uuid.UUID | None,
                 storage: Storage, attempts: int):  # fmt: skip
        self.job_id, self.owner_id, self.kind, self.payload = job_id, owner_id, kind, payload
        self.project_id, self.storage, self.attempts = project_id, storage, attempts
        self._last_pct = 0.0

    @property
    def checkpoint_key(self) -> str:
        return f"checkpoints/{self.job_id}.json"

    async def progress(self, pct: float, extra: dict | None = None) -> None:
        """Write progress and NOTIFY in one transaction (extra carries e.g. loss curve or funnel)."""
        self._last_pct = pct
        async with session_scope() as db:
            job = (await db.execute(select(Job).where(Job.id == self.job_id))).scalar_one()
            job.progress_pct = max(0.0, min(100.0, pct))
            await emit(db, self.owner_id, "job.progress", {"job_id": str(self.job_id), "pct": job.progress_pct, **(extra or {})}, self.job_id)

    async def cancelled(self) -> bool:
        async with session_scope() as db:
            st = (await db.execute(select(Job.status).where(Job.id == self.job_id))).scalar_one_or_none()
        return st == "cancelled"

    async def raise_if_cancelled(self) -> None:
        if await self.cancelled():
            raise JobCancelled

    async def save_checkpoint(self, state: dict) -> None:
        """Checkpoint to S3 after each chunk: a Spot reclaim costs one chunk, not the whole job."""
        await self.storage.put(self.checkpoint_key, json.dumps(state, default=str).encode(), "application/json")

    async def load_checkpoint(self) -> dict | None:
        if await self.storage.exists(self.checkpoint_key):
            return json.loads(await self.storage.get(self.checkpoint_key))
        return None

    async def clear_checkpoint(self) -> None:
        await self.storage.delete(self.checkpoint_key)

    async def notify(self, kind: str, payload: dict) -> None:
        async with session_scope() as db:
            await emit(db, self.owner_id, kind, {"job_id": str(self.job_id), **payload}, self.job_id)


Handler = Callable[[JobContext], Awaitable[dict | None]]
HANDLERS: dict[str, Handler] = {}


def handles(kind: str):
    def deco(fn: Handler) -> Handler:
        HANDLERS[kind] = fn
        return fn

    return deco


def is_permanent(exc: BaseException) -> bool:
    """Errors a retry cannot fix: invalid input, a missing record or file, a programming error. Network and provider
    trouble (Upstream, timeouts, connection errors) is still retried."""
    if isinstance(exc, Upstream):
        return False
    return isinstance(exc, (AppError, FileNotFoundError, PermissionError, ValueError, KeyError, TypeError))


class JobRunner:
    def __init__(self, queue: Queue, queue_name: str, storage: Storage | None = None):
        self.queue, self.queue_name, self.storage = queue, queue_name, storage or get_storage()
        self.settings = get_settings()

    async def claim(self, job_id: uuid.UUID) -> Job | None:
        """Exactly one worker wins: queued → running, or a *stale* running row (crashed worker)."""
        now = utcnow()
        async with session_scope() as db:
            row = (await db.execute(select(Job.status, Job.attempts, Job.heartbeat_at).where(Job.id == job_id))).one_or_none()
        if row is not None and row.status == "running" and row.attempts >= self.settings.max_attempts and (row.heartbeat_at is None or as_utc(row.heartbeat_at) < now - STALE_AFTER):
            # Poison job: its worker keeps dying. Stop reclaiming it once the attempt budget is spent.
            await self._finish(job_id, "failed", error=f"worker died {row.attempts} times while running this job; giving up")
            return None
        async with session_scope() as db:
            res = await db.execute(
                update(Job).where(Job.id == job_id, (Job.status == "queued") | ((Job.status == "running") & ((Job.heartbeat_at.is_(None)) | (Job.heartbeat_at < now - STALE_AFTER))))
                .values(status="running", attempts=Job.attempts + 1, started_at=now, heartbeat_at=now)
            )  # fmt: skip
            if res.rowcount == 0:
                return None
            job = (await db.execute(select(Job).where(Job.id == job_id))).scalar_one()
            await emit(db, job.owner_id, "job.progress", {"job_id": str(job.id), "pct": job.progress_pct, "status": "running"}, job.id)
            return job

    async def _heartbeat(self, job_id: uuid.UUID, msg: Message) -> None:
        """Healthy workers keep extending the visibility timeout; a hung one stops, so the message
        reappears and the job is retried. AWS Batch one-shot jobs have no queue receipt to extend."""
        while True:
            await asyncio.sleep(HEARTBEAT_SECONDS)
            async with session_scope() as db:
                await db.execute(update(Job).where(Job.id == job_id, Job.status == "running").values(heartbeat_at=utcnow()))
            if msg.receipt:
                await self.queue.extend(self.queue_name, msg, VISIBILITY)

    async def _ack(self, msg: Message) -> None:
        if msg.receipt:
            await self.queue.delete(self.queue_name, msg)

    async def _extend(self, msg: Message, seconds: int) -> None:
        if msg.receipt:
            await self.queue.extend(self.queue_name, msg, seconds)

    async def run_job(self, job_id: uuid.UUID) -> str:
        """Run one AWS Batch job ID, waiting out duplicate submissions and reclaiming crashed work."""
        msg = Message(id=f"batch-{job_id}", body={"job_id": str(job_id)}, receipt="", receive_count=1)
        retry_number = 0
        while True:
            async with session_scope() as db:
                job = (await db.execute(select(Job).where(Job.id == job_id))).scalar_one_or_none()
                if job is None or job.status not in ("queued", "running"):
                    return "dropped"
                active = job.status == "running" and job.heartbeat_at is not None and job.heartbeat_at >= utcnow() - STALE_AFTER
            if active:
                await asyncio.sleep(5)
                continue

            outcome = await self.handle(msg)
            if outcome == "retry":
                retry_number += 1
                await asyncio.sleep(min(2**retry_number * 5, 60))
                continue
            if outcome == "dropped":
                # Another Batch submission may have won the claim; wait for it to finish or go stale.
                await asyncio.sleep(5)
                continue
            return outcome

    async def handle(self, msg: Message) -> str:
        """Process one message. Returns an outcome tag (useful for tests and logs)."""
        try:
            job_id = uuid.UUID(msg.body["job_id"])
        except (KeyError, ValueError):
            await self._ack(msg)
            return "malformed"
        job = await self.claim(job_id)
        if job is None:  # duplicate delivery, cancelled, or already finished
            await self._ack(msg)
            return "dropped"
        handler = HANDLERS.get(job.kind)
        ctx = JobContext(job.id, job.owner_id, job.kind, dict(job.payload or {}), job.project_id, self.storage, job.attempts)
        beat = asyncio.create_task(self._heartbeat(job.id, msg))
        try:
            if handler is None:
                raise RuntimeError(f"no handler registered for job kind {job.kind!r}")
            result = await handler(ctx)
            await self._finish(job.id, "succeeded", result=result or {})
            with contextlib.suppress(Exception):  # a cleanup failure must not turn a finished job back into a retry
                await ctx.clear_checkpoint()
            await self._ack(msg)
            return "succeeded"
        except JobParked:
            async with session_scope() as db:
                await db.execute(update(Job).where(Job.id == job.id, Job.status == "running").values(status="parked", attempts=0))
            await self._ack(msg)
            await self._recheck_parked(job.id)
            return "parked"
        except JobCancelled:
            await self._finish(job.id, "cancelled")  # keeps whatever the handler already produced
            await self._ack(msg)
            return "cancelled"
        except asyncio.CancelledError:
            if not msg.receipt:  # a Batch retry has no SQS message to redeliver
                async with session_scope() as db:
                    await db.execute(
                        update(Job).where(Job.id == job.id, Job.status == "running").values(
                            status="queued", started_at=None, heartbeat_at=None, dispatched_at=None
                        )
                    )
            raise  # queue messages reappear; Batch retries its one-shot job after Spot reclaim
        except Exception as exc:
            log.exception("job %s (%s) failed on attempt %d", job.id, job.kind, job.attempts)
            err = "".join(traceback.format_exception_only(type(exc), exc)).strip()[:2000]
            if job.attempts >= self.settings.max_attempts or is_permanent(exc):  # a bad input or a missing file will fail the same way again: say so now
                await self._finish(job.id, "failed", error=err)
                await self._ack(msg)
                return "failed"
            async with session_scope() as db:  # back to queued; the delivery mechanism retries it
                await db.execute(update(Job).where(Job.id == job.id, Job.status == "running").values(status="queued", error=err))  # never resurrect a cancelled or finished job
            await self._extend(msg, min(2 ** job.attempts * 5, 60))
            return "retry"
        finally:
            beat.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await beat

    async def _finish(self, job_id: uuid.UUID, status: str, result: dict | None = None, error: str | None = None) -> None:
        async with session_scope() as db:
            job = (await db.execute(select(Job).where(Job.id == job_id))).scalar_one()
            if job.status == "cancelled" and status == "succeeded":
                status = "cancelled"  # a cancel that raced the final write wins
            if job.status in ("succeeded", "cancelled") and status == "failed":
                return  # a late failure never overwrites a terminal state
            if job.status not in ("running", "cancelled"):
                return  # already terminal, or retried/re-queued meanwhile: a stale worker must not touch it
            if job.status == "cancelled":
                # JobService.cancel already audited and emitted job.done; finishing is idempotent and quiet.
                job.finished_at = job.finished_at or utcnow()
                if result is not None:
                    job.result = result
                await self._wake_parent_step(db, job, "cancelled")
                return
            job.status, job.finished_at, job.error = status, utcnow(), error
            if status == "failed" and job.kind == "validation":
                from app.services.uploads import mark_validation_failed

                await mark_validation_failed(db, job.id)
            if status == "succeeded":
                job.progress_pct, job.result = 100.0, result
            elif result is not None:
                job.result = result
            await audit.record(db, None, "job", job.id, f"finish:{status}", actor_kind="system")
            await emit(db, job.owner_id, "job.done", {"job_id": str(job.id), "status": status, "result_url": (result or {}).get("result_url"), "error": error}, job.id)
            text = notification_text(job.kind, status, result or {})
            if job.kind != "agent_run":
                db.add(Notification(user_id=job.owner_id, job_id=job.id, text=text))
            await self._wake_parent_step(db, job, status)
            alert = await _email_alert(db, job, status, text)
        if alert is not None:  # after the commit: a slow or failing mail server never touches the job's transaction
            from app.clients.email import send_email

            await send_email(*alert)

    async def _wake_parent_step(self, db, job: Job, status: str) -> None:
        await wake_parent_step(db, job, status)

    async def _recheck_parked(self, job_id: uuid.UUID) -> None:
        """Close the lost-wakeup window: the awaited child may have finished after the engine committed
        `waiting_job` but before this run flipped running → parked, when `requeue_parked` matched no row."""
        from app.models.ai import AgentRun, AgentStep

        try:
            async with session_scope() as db:
                rows = (await db.execute(
                    select(AgentStep, Job).join(AgentRun, AgentRun.id == AgentStep.agent_run_id).join(Job, Job.id == AgentStep.child_job_id)
                    .where(AgentRun.job_id == job_id, AgentStep.status == "waiting_job", Job.status.in_(("succeeded", "failed", "cancelled")))
                )).all()  # fmt: skip
                for _step, child in rows:
                    await wake_parent_step(db, child, child.status)
        except Exception:
            log.exception("parked-run recheck failed for job %s", job_id)

    async def run_forever(self, stop: asyncio.Event) -> None:
        """Long-poll loop with periodic recovery of committed-but-unsent jobs."""
        from app.services.jobs import JobService

        reap_interval = timedelta(minutes=5).total_seconds()
        next_reap = 0.0
        while not stop.is_set():
            now = asyncio.get_running_loop().time()
            if now >= next_reap:
                try:
                    async with session_scope() as db:
                        recovered = await JobService(db).requeue_unsent(queue_name=self.queue_name)
                    if recovered:
                        log.warning("requeued %d unsent jobs on %s queue", recovered, self.queue_name)
                except Exception:
                    log.exception("unsent-job reaper failed on %s queue", self.queue_name)
                next_reap = now + reap_interval
            try:
                msg = await self.queue.receive(self.queue_name, wait_seconds=20, visibility=VISIBILITY)
            except Exception:
                log.exception("receive failed; backing off")
                await asyncio.sleep(2)
                continue
            if msg is None:
                continue
            await self.handle(msg)


async def wake_parent_step(db, job: Job, status: str) -> None:
    """A Discovery step waiting on this job moves on; the run itself held no worker meanwhile."""
    from app.models.ai import AgentRun, AgentStep

    step = (await db.execute(select(AgentStep).where(AgentStep.child_job_id == job.id, AgentStep.status == "waiting_job"))).scalar_one_or_none()
    if step is None:
        return
    step.status = "done" if status == "succeeded" else "failed"
    step.actual_cents = max(step.actual_cents, job.actual_cents or step.est_cents)
    step.result_ref = {"job_id": str(job.id), "status": status, "result": job.result or {}, "error": job.error}
    step.summary = step.summary or f"{job.kind} {status}"
    run = (await db.execute(select(AgentRun).where(AgentRun.id == step.agent_run_id))).scalar_one()
    run.spent_cents += step.actual_cents - step.est_cents if step.actual_cents > step.est_cents else 0
    await emit(db, run.user_id, "agent.step", {"run_id": str(run.id), "n": step.step_no, "status": step.status, "summary": step.summary}, run.job_id)
    if run.job_id:
        await requeue_parked(db, run.job_id)


EMAIL_KINDS = {"batch_screen", "generation", "docking", "training", "render", "retrosynthesis", "report", "agent_run"}


async def _email_alert(db, job: Job, status: str, text: str) -> tuple[str, str, str, str] | None:
    """(to, subject, text, html) for a long job the owner wants emails about, else None."""
    from app.config import get_settings
    from app.models.base import as_utc
    from app.models.core import User

    s = get_settings()
    if job.kind not in EMAIL_KINDS or status not in ("succeeded", "failed") or job.started_at is None:
        return None
    if (as_utc(job.finished_at) - as_utc(job.started_at)).total_seconds() < s.email_min_job_seconds:
        return None
    user = await db.get(User, job.owner_id)
    if user is None or not user.email_alerts or user.deleted_at is not None:
        return None
    from app.emails.templates import job_finished
    from app.models.core import Project

    if job.kind == "agent_run":
        text = "Every step has run and the research report is ready." if status == "succeeded" else "The campaign stopped with an error. Open it to see which step failed."
    project = (await db.get(Project, job.project_id)).name if job.project_id else None
    link = f"{s.app_url.rstrip('/')}/app/jobs?job={job.id}"
    mail = job_finished(job.kind, status, text, job.result or {}, link, project)
    return user.email, mail.subject, mail.text, mail.html


def notification_text(kind: str, status: str, result: dict) -> str:
    """Contextual copy ("127 candidates passed your constraints"), not "Job completed"."""
    if status != "succeeded":
        return f"Your {kind.replace('_', ' ')} job {status}."
    if kind == "batch_screen":
        return f"Screening finished: {result.get('n_screened', 0)} molecules scored, {result.get('n_passed', 0)} passed your constraints."
    if kind == "generation":
        return f"Generation finished: {result.get('n_candidates', 0)} candidates, {result.get('n_passed', 0)} passed your constraints."
    if kind == "docking":
        return f"Docking finished: best score {result.get('best_score', 'n/a')} kcal/mol."
    if kind == "training":
        return "Training finished: results are ready next to the classical baseline."
    if kind == "validation":
        return f"Validation finished: {result.get('valid', 0)} valid molecules, {result.get('errors', 0)} errors."
    return f"Your {kind.replace('_', ' ')} job finished."


_ = Any


async def requeue_parked(db, job_id: uuid.UUID) -> None:
    """Wake a parked long-lived job: parked → queued, then send its message again."""
    from sqlalchemy import event

    from app.clients.queue import get_queue

    queue_name = (await db.execute(select(Job.queue).where(Job.id == job_id))).scalar_one_or_none()
    if queue_name is None:
        return
    res = await db.execute(
        update(Job).where(Job.id == job_id, Job.status.in_(("parked", "awaiting_approval")))
        .values(status="queued", dispatched_at=None, started_at=None, heartbeat_at=None)
    )  # fmt: skip
    if not res.rowcount:
        return

    def _send(_s) -> None:
        async def send_and_mark() -> None:
            try:
                await get_queue().send(queue_name, {"job_id": str(job_id), "kind": "agent_run"})
            except Exception:
                log.exception("could not wake parked job %s on %s; the unsent-job reaper will retry", job_id, queue_name)
                return
            try:
                async with session_scope() as s2:
                    await s2.execute(update(Job).where(Job.id == job_id, Job.status == "queued", Job.dispatched_at.is_(None)).values(dispatched_at=utcnow()))
            except Exception:
                log.exception("woke job %s but dispatch marking failed", job_id)

        asyncio.get_running_loop().create_task(send_and_mark())

    event.listen(db.sync_session, "after_commit", _send, once=True)
