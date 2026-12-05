"""Regression tests for job-runner hardening: poison jobs, lost wakeups, quantum cap, upload state."""

import asyncio
import threading
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.clients.queue import get_queue
from app.core.db import session_scope
from app.core.errors import Conflict, QuotaExceeded
from app.jobs import runner as R
from app.models.ai import AgentRun, AgentStep
from app.models.base import utcnow
from app.models.jobs import Job, Upload
from app.services.jobs import JobService
from tests.conftest import auth
from tests.test_jobs import handlers, make_job, run_one, send, status  # noqa: F401

A = auth("alice")


async def mkproject(client):
    return (await client.post("/projects", json={"name": "P"}, headers=A)).json()["id"]


async def test_poison_job_fails_instead_of_being_reclaimed_forever(users, handlers):
    handlers["purge"] = lambda ctx: None
    jid = await make_job(users["alice"])
    async with session_scope() as db:  # claimed three times, each worker died
        await db.execute(update(Job).where(Job.id == jid).values(status="running", attempts=3, heartbeat_at=utcnow() - timedelta(minutes=10)))
    await send(jid)
    _, outcome = await run_one()
    j = await status(jid)
    assert outcome == "dropped" and j.status == "failed" and "giving up" in j.error


async def test_reaper_fails_poison_jobs_instead_of_resending(users):
    jid = await make_job(users["alice"])
    old = utcnow() - timedelta(minutes=30)
    async with session_scope() as db:
        await db.execute(update(Job).where(Job.id == jid).values(status="running", attempts=3, heartbeat_at=old, dispatched_at=old))
    async with session_scope() as db:
        assert await JobService(db).requeue_unsent() == 0
    assert (await status(jid)).status == "failed" and get_queue().depth("cpu") == 0


async def _parked_run(client, users, child_status):
    pid = await mkproject(client)
    parent, child = await make_job(users["alice"], "agent_run", key="p"), await make_job(users["alice"], key="c")
    async with session_scope() as db:
        run = AgentRun(user_id=users["alice"], project_id=uuid.UUID(pid), job_id=parent, goal="g", playbook="p", budget_cents=100)
        db.add(run)
        await db.flush()
        db.add(AgentStep(agent_run_id=run.id, step_no=1, tool="t", status="waiting_job", child_job_id=child))
        await db.execute(update(Job).where(Job.id == child).values(status=child_status, finished_at=utcnow()))
    return parent, child


async def test_child_finishing_before_parent_parks_still_wakes_the_run(client, users, handlers):
    parent, child = await _parked_run(client, users, "succeeded")  # child already done: requeue_parked will have matched no row

    async def park(ctx):
        raise R.JobParked

    handlers["agent_run"] = park
    await send(parent, "agent_run")
    _, outcome = await run_one()
    await asyncio.sleep(0.05)
    assert outcome == "parked"
    assert (await status(parent)).status == "queued" and get_queue().depth("cpu") == 1
    async with session_scope() as db:
        step = (await db.execute(select(AgentStep).where(AgentStep.child_job_id == child))).scalar_one()
        assert step.status == "done"


async def test_requeue_parked_uses_the_jobs_queue_and_resets_dispatch(users):
    jid = await make_job(users["alice"])
    async with session_scope() as db:
        await db.execute(update(Job).where(Job.id == jid).values(status="parked", queue="heavy", dispatched_at=utcnow()))
    async with session_scope() as db:
        await R.requeue_parked(db, jid)
    await asyncio.sleep(0.05)
    j = await status(jid)
    assert j.status == "queued" and get_queue().depth("heavy") == 1 and get_queue().depth("cpu") == 0
    assert j.dispatched_at is not None  # marked again after the send


async def test_quantum_cap_sums_the_last_24h_of_hardware_jobs(users):
    from app.config import get_settings

    cap = get_settings().daily_quantum_shots_cap
    hw = lambda n: {"backend": "real_hardware", "shots": n}  # noqa: E731
    async with session_scope() as db:
        await JobService(db).create(users["alice"], "training", hw(cap - 100), defer_send=True)
    async with session_scope() as db:
        await db.execute(update(Job).where(Job.owner_id == users["alice"]).values(status="succeeded"))
    async with session_scope() as db:
        with pytest.raises(QuotaExceeded):
            await JobService(db).create(users["alice"], "training", hw(200), defer_send=True)  # each is under the cap, the sum is not
        await JobService(db).create(users["alice"], "training", hw(100), defer_send=True)
        await JobService(db).create(users["bob"], "training", hw(cap), defer_send=True)  # other users unaffected
    async with session_scope() as db:  # usage older than a day no longer counts
        await db.execute(update(Job).where(Job.owner_id == users["alice"]).values(created_at=utcnow() - timedelta(days=2)))
        await JobService(db).create(users["alice"], "training", hw(cap), defer_send=True)


async def _validating_upload(client, users):
    pid = await mkproject(client)
    jid = await make_job(users["alice"], "validation", {})
    async with session_scope() as db:
        up = Upload(user_id=users["alice"], project_id=uuid.UUID(pid), filename="x.csv", s3_key="k", status="validating", validation_job_id=jid)
        db.add(up)
        await db.flush()
        return up.id, jid


async def _upload_status(uid):
    async with session_scope() as db:
        return (await db.execute(select(Upload.status).where(Upload.id == uid))).scalar_one()


async def test_failed_validation_job_fails_the_upload(client, users, handlers):
    uid, jid = await _validating_upload(client, users)

    async def boom(ctx):
        raise RuntimeError("bad")

    handlers["validation"] = boom
    async with session_scope() as db:
        await db.execute(update(Job).where(Job.id == jid).values(attempts=2))  # the next failure is the last
    await send(jid, "validation")
    _, outcome = await run_one()
    assert outcome == "failed" and await _upload_status(uid) == "failed"


async def test_cancelled_validation_job_fails_the_upload(client, users):
    uid, jid = await _validating_upload(client, users)
    async with session_scope() as db:
        await JobService(db).cancel(users["alice"], jid)
    assert await _upload_status(uid) == "failed"


async def test_validation_handler_notices_cancel(client, users, monkeypatch):
    from app.clients.storage import get_storage
    from app.jobs.handlers import validation

    uid, jid = await _validating_upload(client, users)
    storage = get_storage()
    await storage.put("k", b"smiles\n" + b"CCO\n" * 3000)
    async with session_scope() as db:
        await db.execute(update(Job).where(Job.id == jid).values(status="cancelled"))
    seen = {}
    orig = validation.validate_upload

    def spy(*a, **k):
        r = orig(*a, **k)
        seen["rows"] = r.total_rows
        seen["valid"] = r.valid
        return r

    monkeypatch.setattr(validation, "validate_upload", spy)
    ctx = R.JobContext(jid, users["alice"], "validation", {"upload_id": str(uid)}, None, storage, 1)
    with pytest.raises(R.JobCancelled):
        await validation.run(ctx)
    assert seen["valid"] < 3000  # stopped early rather than validating every row


async def test_retry_refuses_a_cancelled_job_still_running_elsewhere(users):
    jid = await make_job(users["alice"])
    async with session_scope() as db:
        await db.execute(update(Job).where(Job.id == jid).values(status="cancelled", started_at=utcnow(), heartbeat_at=utcnow()))
    async with session_scope() as db:
        with pytest.raises(Conflict):
            await JobService(db).retry(users["alice"], jid)
    async with session_scope() as db:
        await db.execute(update(Job).where(Job.id == jid).values(heartbeat_at=utcnow() - timedelta(minutes=5)))
    async with session_scope() as db:
        assert (await JobService(db).retry(users["alice"], jid)).status == "queued"


async def test_cancel_then_worker_unwind_emits_job_done_once(users, handlers):
    from app.models.jobs import JobEvent

    async def slow(ctx):
        async with session_scope() as db:
            await JobService(db).cancel(users["alice"], ctx.job_id)
        await ctx.raise_if_cancelled()

    handlers["purge"] = slow
    jid = await make_job(users["alice"])
    await send(jid)
    _, outcome = await run_one()
    assert outcome == "cancelled"
    async with session_scope() as db:
        evs = (await db.execute(select(JobEvent).where(JobEvent.job_id == jid, JobEvent.kind == "job.done"))).scalars().all()
    assert len(evs) == 1
    # finishing again is a no-op
    await R.JobRunner(get_queue(), "cpu")._finish(jid, "cancelled")
    async with session_scope() as db:
        evs = (await db.execute(select(JobEvent).where(JobEvent.job_id == jid, JobEvent.kind == "job.done"))).scalars().all()
    assert len(evs) == 1 and (await status(jid)).status == "cancelled"


async def test_screen_chunk_predicts_off_the_event_loop(client, users, fake_engine):
    from app.services.screening import ScreeningService

    pid = uuid.UUID(await mkproject(client))
    threads = []
    real = fake_engine.predict
    fake_engine.predict = lambda smiles: (threads.append(threading.get_ident()), real(smiles))[1]
    async with session_scope() as db:
        out = await ScreeningService(db).screen_chunk(users["alice"], pid, ["CCO"], [None], None, None)
    assert out and threads and threads[0] != threading.get_ident()


def test_valid_rows_file_keeps_warnings_for_include_warnings_false():
    import json

    from app.chem.upload_validation import ValidRow
    from app.jobs.handlers.validation import _row_json

    assert json.loads(_row_json(ValidRow(1, "CCO", "KEY", warnings=["metal"])))["warnings"] == ["metal"]
