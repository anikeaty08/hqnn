import asyncio
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.clients.queue import get_queue
from app.core.db import session_scope
from app.core.errors import Invalid, NotFound, QuotaExceeded
from app.jobs import runner as R
from app.models.base import utcnow
from app.models.jobs import Job, JobEvent
from app.models.support import Notification
from app.services.jobs import JobService, estimate_cents, queue_for




@pytest.fixture
def handlers(monkeypatch):
    """Replace the real handlers with test doubles for the cheap 'purge' kind."""
    h = {}
    monkeypatch.setattr(R, "HANDLERS", h)
    return h


async def make_job(user, kind="purge", payload=None, key=None, project=None):
    async with session_scope() as db:
        job = await JobService(db).create(user, kind, payload or {}, project_id=project, idempotency_key=key, defer_send=True)
        return job.id


async def send(job_id, kind="purge"):
    await get_queue().send("cpu", {"job_id": str(job_id), "kind": kind})


async def status(job_id):
    async with session_scope() as db:
        return (await db.execute(select(Job).where(Job.id == job_id))).scalar_one()


async def run_one(handlers_=None):
    msg = await get_queue().receive("cpu", 0, visibility=5)
    assert msg is not None
    return msg, await R.JobRunner(get_queue(), "cpu").handle(msg)


def test_queue_routing_and_cost_estimates():
    assert queue_for("training") == queue_for("docking") == queue_for("render") == "heavy"
    assert queue_for("batch_screen") == queue_for("generation") == queue_for("agent_run") == "cpu"
    assert queue_for("retrosynthesis") == "retro"
    assert estimate_cents("batch_screen", {"n_molecules": 1000}) >= 1 and estimate_cents("validation", {}) == 0
    assert estimate_cents("docking", {"n_ligands": 10}) > estimate_cents("docking", {"n_ligands": 1})


async def test_idempotency_key_makes_one_job(users):
    a = await make_job(users["alice"], key="k1")
    b = await make_job(users["alice"], key="k1")
    c = await make_job(users["alice"], key="k2")
    d = await make_job(users["bob"], key="k1")  # keys are per user
    assert a == b and len({a, c, d}) == 3


async def test_unknown_kind_rejected(users):
    async with session_scope() as db:
        with pytest.raises(Invalid):
            await JobService(db).create(users["alice"], "mine_bitcoin", {})


async def test_successful_job_lifecycle_emits_events_and_notification(users, handlers):
    async def ok(ctx):
        await ctx.progress(50.0, {"screened": 5})
        return {"n_screened": 5}

    handlers["purge"] = ok
    jid = await make_job(users["alice"])
    await send(jid)
    msg, outcome = await run_one()
    j = await status(jid)
    assert outcome == "succeeded" and j.status == "succeeded" and j.progress_pct == 100 and j.result == {"n_screened": 5} and j.attempts == 1 and j.finished_at
    assert get_queue().depth("cpu") == 0  # message deleted
    async with session_scope() as db:
        ev = (await db.execute(select(JobEvent).where(JobEvent.user_id == users["alice"]).order_by(JobEvent.id))).scalars().all()
        notes = (await db.execute(select(Notification).where(Notification.user_id == users["alice"]))).scalars().all()
    kinds = [e.kind for e in ev]
    assert kinds[0] == "job.progress" and "job.done" in kinds and [e.id for e in ev] == sorted(e.id for e in ev)  # monotonic event ids
    assert any(e.payload.get("screened") == 5 for e in ev) and len(notes) == 1


async def test_duplicate_delivery_is_harmless(users, handlers):
    calls = []

    async def once(ctx):
        calls.append(1)

    handlers["purge"] = once
    jid = await make_job(users["alice"])
    await send(jid)
    await send(jid)  # SQS delivers at least once
    await run_one()
    _, outcome = await run_one()
    assert len(calls) == 1 and outcome == "dropped" and get_queue().depth("cpu") == 0


async def test_concurrent_claim_has_exactly_one_winner(users):
    jid = await make_job(users["alice"])
    runner = R.JobRunner(get_queue(), "cpu")
    won = await asyncio.gather(*[runner.claim(jid) for _ in range(8)])
    assert sum(1 for w in won if w is not None) == 1


async def test_failure_retries_then_fails_after_third_attempt_with_last_error(users, handlers):
    async def boom(ctx):
        raise RuntimeError("model exploded")

    handlers["purge"] = boom
    jid = await make_job(users["alice"])
    await send(jid)
    outcomes = []
    for _ in range(3):
        msg = await get_queue().receive("cpu", 0, visibility=5)
        # make the retry visible immediately instead of waiting out the backoff
        outcomes.append(await R.JobRunner(get_queue(), "cpu").handle(msg))
        for m in get_queue()._msgs.get("cpu", {}).values():
            m["visible_at"] = 0
    j = await status(jid)
    assert outcomes == ["retry", "retry", "failed"] and j.status == "failed" and j.attempts == 3 and "model exploded" in j.error
    assert get_queue().depth("cpu") == 0


async def test_retry_button_resets_attempts(users, handlers):
    async def boom(ctx):
        raise RuntimeError("x")

    handlers["purge"] = boom
    jid = await make_job(users["alice"])
    async with session_scope() as db:
        await db.execute(update(Job).where(Job.id == jid).values(status="failed", attempts=3, error="x"))
    async with session_scope() as db:
        await JobService(db).retry(users["alice"], jid)
    j = await status(jid)
    assert j.status == "queued" and j.attempts == 0 and j.error is None
    async with session_scope() as db:
        with pytest.raises(NotFound):
            await JobService(db).retry(users["eve"], jid)


async def test_cancel_between_chunks_keeps_what_was_made(users, handlers):
    made = []

    async def chunks(ctx):
        for i in range(5):
            await ctx.raise_if_cancelled()
            made.append(i)
            await ctx.progress(20.0 * (i + 1))
            if i == 1:
                async with session_scope() as db:
                    await JobService(db).cancel(users["alice"], ctx.job_id)

    handlers["purge"] = chunks
    jid = await make_job(users["alice"])
    await send(jid)
    _, outcome = await run_one()
    j = await status(jid)
    assert made == [0, 1] and outcome == "cancelled" and j.status == "cancelled"


async def test_cancel_is_owner_only_and_idempotent(users):
    jid = await make_job(users["alice"])
    async with session_scope() as db:
        with pytest.raises(NotFound):
            await JobService(db).cancel(users["eve"], jid)  # another user's job looks absent
        await JobService(db).cancel(users["alice"], jid)
        assert (await JobService(db).cancel(users["alice"], jid)).status == "cancelled"


async def test_cancelled_job_message_is_dropped(users, handlers):
    called = []
    handlers["purge"] = lambda ctx: called.append(1)
    jid = await make_job(users["alice"])
    async with session_scope() as db:
        await JobService(db).cancel(users["alice"], jid)
    await send(jid)
    _, outcome = await run_one()
    assert outcome == "dropped" and not called


async def test_crashed_worker_job_is_reclaimed_after_heartbeat_goes_stale(users, handlers):
    async def ok(ctx):
        return {"resumed_attempt": ctx.attempts}

    handlers["purge"] = ok
    jid = await make_job(users["alice"])
    async with session_scope() as db:  # a worker claimed it and then died long ago
        await db.execute(update(Job).where(Job.id == jid).values(status="running", attempts=1, heartbeat_at=utcnow() - timedelta(minutes=10)))
    await send(jid)
    _, outcome = await run_one()
    j = await status(jid)
    assert outcome == "succeeded" and j.result["resumed_attempt"] == 2


async def test_fresh_running_job_is_not_stolen(users, handlers):
    handlers["purge"] = lambda ctx: None
    jid = await make_job(users["alice"])
    async with session_scope() as db:
        await db.execute(update(Job).where(Job.id == jid).values(status="running", attempts=1, heartbeat_at=utcnow()))
    await send(jid)
    _, outcome = await run_one()
    assert outcome == "dropped"


async def test_checkpoint_resume_and_cleanup(users, handlers):
    seen = {}

    async def h(ctx):
        seen["resumed"] = await ctx.load_checkpoint()
        await ctx.save_checkpoint({"done": 3})

    handlers["purge"] = h
    jid = await make_job(users["alice"])
    await send(jid)
    await run_one()
    assert seen["resumed"] is None
    async with session_scope() as db:  # the checkpoint is deleted once the job succeeds
        pass
    ctx = R.JobContext(jid, users["alice"], "purge", {}, None, R.get_storage(), 1)
    assert await ctx.load_checkpoint() is None


async def test_unknown_handler_and_malformed_messages(users, handlers):
    jid = await make_job(users["alice"])  # no handler registered for 'purge'
    await send(jid)
    outcomes = []
    for _ in range(3):
        msg = await get_queue().receive("cpu", 0, visibility=5)
        outcomes.append(await R.JobRunner(get_queue(), "cpu").handle(msg))
        for m in get_queue()._msgs.get("cpu", {}).values():
            m["visible_at"] = 0
    assert outcomes[-1] == "failed" and "no handler" in (await status(jid)).error
    await get_queue().send("cpu", {"nonsense": True})
    msg = await get_queue().receive("cpu", 0)
    assert await R.JobRunner(get_queue(), "cpu").handle(msg) == "malformed"


async def test_parked_job_holds_no_worker_and_wakes(users, handlers):
    async def park(ctx):
        raise R.JobParked

    handlers["purge"] = park
    jid = await make_job(users["alice"])
    await send(jid)
    _, outcome = await run_one()
    assert outcome == "parked" and (await status(jid)).status == "parked" and get_queue().depth("cpu") == 0
    async with session_scope() as db:
        await R.requeue_parked(db, jid)
    await asyncio.sleep(0.05)  # the after-commit send is scheduled on the loop
    assert (await status(jid)).status == "queued" and get_queue().depth("cpu") == 1


async def test_concurrency_quota_and_sweep_exemption(users):
    from app.config import get_settings

    limit = get_settings().per_user_concurrent_jobs
    for i in range(limit):
        await make_job(users["alice"], key=f"q{i}")
    async with session_scope() as db:
        with pytest.raises(QuotaExceeded):
            await JobService(db).create(users["alice"], "purge", {}, defer_send=True)
        await JobService(db).create(users["alice"], "purge", {"sweep_id": "x"}, defer_send=True)  # a sweep fans out by design
        await JobService(db).create(users["bob"], "purge", {}, defer_send=True)  # other users unaffected


async def test_daily_quantum_shot_cap(users):
    async with session_scope() as db:
        with pytest.raises(QuotaExceeded, match="shots"):
            await JobService(db).create(users["alice"], "training", {"backend": "real_hardware", "shots": 10**7}, defer_send=True)


async def test_reaper_requeues_jobs_that_were_never_sent(users):
    jid = await make_job(users["alice"])
    async with session_scope() as db:
        await db.execute(update(Job).where(Job.id == jid).values(created_at=utcnow() - timedelta(minutes=30)))
    async with session_scope() as db:
        assert await JobService(db).requeue_unsent() == 1
        job = (await db.execute(select(Job).where(Job.id == jid))).scalar_one()
        assert job.dispatched_at is not None
        assert await JobService(db).requeue_unsent() == 0
    assert get_queue().depth("cpu") == 1


async def test_reaper_only_requeues_its_queue(users):
    cpu_id = await make_job(users["alice"])
    async with session_scope() as db:
        retro = await JobService(db).create(users["alice"], "retrosynthesis", {"smiles": "CCO"}, defer_send=True)
        await db.execute(update(Job).where(Job.id.in_([cpu_id, retro.id])).values(created_at=utcnow() - timedelta(minutes=30)))
    async with session_scope() as db:
        assert await JobService(db).requeue_unsent(queue_name="retro") == 1
    assert get_queue().depth("retro") == 1
    assert get_queue().depth("cpu") == 0  # the retro reaper leaves CPU work untouched


async def test_retry_resets_worker_timestamps(users):
    jid = await make_job(users["alice"])
    async with session_scope() as db:
        await db.execute(update(Job).where(Job.id == jid).values(
            status="failed", started_at=utcnow(), finished_at=utcnow(), error="transient"))
    async with session_scope() as db:
        retried = await JobService(db).retry(users["alice"], jid)
        assert retried.status == "queued"
        assert retried.started_at is None
        assert retried.heartbeat_at is None
        assert retried.dispatched_at is None


async def test_batch_one_shot_runs_the_persisted_job_without_a_queue_receipt(users, handlers):
    async with session_scope() as db:
        job = await JobService(db).create(users["alice"], "training", {}, defer_send=True)
        job_id = job.id
    seen = []

    async def train(ctx):
        seen.append(ctx.job_id)
        return {"trained": True}

    handlers["training"] = train
    outcome = await R.JobRunner(get_queue(), "heavy").run_job(job_id)

    assert outcome == "succeeded"
    assert seen == [job_id]
    assert (await status(job_id)).result == {"trained": True}
    assert get_queue().depth("heavy") == 0


async def test_job_visibility_owner_and_project_members_only(users):
    from app.services.projects import ProjectService

    async with session_scope() as db:
        p = await ProjectService(db).create(users["alice"], "P")
    jid = await make_job(users["alice"], project=p.id)
    async with session_scope() as db:
        assert (await JobService(db).get(users["alice"], jid)).id == jid
        with pytest.raises(NotFound):
            await JobService(db).get(users["eve"], jid)


_ = uuid
