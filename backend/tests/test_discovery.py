import uuid

import pytest
from sqlalchemy import select

from app.agents import catalog, playbooks
from app.agents.discovery import DiscoveryEngine, DiscoveryService, StepOutcome
from app.clients.queue import get_queue
from app.core.db import session_scope
from app.core.errors import Conflict, Invalid, NotFound
from app.jobs import handlers

handlers.register_all()
from app.jobs.runner import JobRunner
from app.models.ai import AgentRun, AgentStep
from app.models.jobs import Job
from app.models.support import AuditLog, Report
from app.services.jobs import JobService
from app.services.projects import ProjectService

CS = str(uuid.uuid4())


class FakeExecutor:
    """Scripted outcomes by tool; records what ran."""

    def __init__(self, script=None):
        self.ran, self.script = [], script or {}

    async def execute(self, db, run, step):
        self.ran.append(step.tool)
        out = self.script.get(step.tool)
        if callable(out):
            return await out(db, run, step)
        return out or StepOutcome("done", f"{step.tool} ok", {"result": {"n_evaluated": 10, "n_passed": 4}}, actual_cents=step.est_cents)


async def project(users):
    async with session_scope() as db:
        return (await ProjectService(db).create(users["alice"], "P")).id


async def propose(users, pid, playbook="optimise", budget=10_000, **params):
    p = {"seed_smiles": "CCO", "constraint_set_id": CS, "pdb_id": "1ABC", **params}
    async with session_scope() as db:
        run, plan = await DiscoveryService(db).propose(users["alice"], pid, "optimise this lead", budget, p, playbook)
        return run.id, plan


async def approve_and_get_run(users, rid, **kw):
    async with session_scope() as db:
        await DiscoveryService(db).approve_plan(users["alice"], rid, **kw)


async def advance(rid, executor, writer=None):
    async with session_scope() as db:
        return await DiscoveryEngine(db, executor, writer).advance(rid)


async def steps(rid):
    async with session_scope() as db:
        return (await db.execute(select(AgentStep).where(AgentStep.agent_run_id == rid).order_by(AgentStep.step_no))).scalars().all()


async def run_row(rid):
    async with session_scope() as db:
        return (await db.execute(select(AgentRun).where(AgentRun.id == rid))).scalar_one()


async def fake_writer(db, run):
    from app.models.support import Report

    r = Report(project_id=run.project_id, created_by=run.user_id, agent_run_id=run.id, title="t", content={})
    db.add(r)
    await db.flush()
    return r.id


# ---- the catalogue and the playbooks -------------------------------------------------------------
def test_ask_ai_has_only_read_tools_by_construction():
    names = catalog.ask_tool_names()
    assert names and all(catalog.TOOLS[n].kind == "read" for n in names)
    assert not set(names) & {"start_screening", "start_generation", "run_docking", "start_training", "save_to_project", "make_report"}


@pytest.mark.parametrize("tool,args,expected", [
    ("predict_properties", {"smiles": ["C"] * 5}, False), ("predict_properties", {"smiles": ["C"] * 50}, True), ("search_literature", {}, False), ("search_web", {}, False),
    ("filter_results", {}, False), ("compare_molecules", {}, False), ("start_screening", {"n_molecules": 50}, False), ("start_screening", {"n_molecules": 5000}, True),
    ("start_generation", {}, True), ("run_docking", {}, True), ("save_to_project", {}, True), ("make_report", {}, False),
    ("start_training", {"backend": "simulator"}, False), ("start_training", {"backend": "noisy_simulator"}, False), ("start_training", {"backend": "real_hardware"}, True),
])  # fmt: skip
def test_approval_gate_policy_matches_the_design_table(tool, args, expected):
    assert catalog.needs_approval(tool, args) is expected


def test_unknown_tool_is_an_error_not_a_free_pass():
    with pytest.raises(KeyError):
        catalog.needs_approval("rm_rf", {})


def test_compose_always_ends_with_a_report_and_costs_each_step():
    plan = playbooks.compose("optimise", "optimise", {"seed_smiles": "CCO", "constraint_set_id": CS, "pdb_id": "1ABC"})
    assert [s.tool for s in plan.steps] == ["start_generation", "filter_results", "save_to_project", "run_docking", "make_report"]
    assert plan.steps[0].needs_approval and plan.steps[0].est_cents > 0 and plan.est_cents == sum(s.est_cents for s in plan.steps) and plan.est_seconds > 0
    assert not plan.steps[-1].needs_approval and playbooks.compose("r", "report", {}).steps[0].tool == "make_report"


@pytest.mark.parametrize("playbook,params,msg", [
    ("optimise", {"constraint_set_id": CS}, "seed"), ("optimise", {"seed_smiles": "C"}, "constraint_set_id"), ("screen", {"constraint_set_id": CS}, "upload"),
    ("dock", {}, "PDB"), ("explain", {}, "molecule"), ("invent", {}, "unknown playbook"),
])  # fmt: skip
def test_playbooks_refuse_missing_parameters_with_a_clear_reason(playbook, params, msg):
    with pytest.raises(playbooks.PlanError, match=msg):
        playbooks.compose("goal", playbook, params)


def test_heuristic_playbook_picks_by_keywords_and_available_parameters():
    h = playbooks.heuristic_playbook
    assert h("optimise this lead", {"seed_smiles": "C"}) == "optimise" and h("dock them", {"pdb_id": "1ABC"}) == "dock"
    assert h("why is this toxic", {"smiles": ["C"]}) == "explain" and h("screen my library", {}) == "screen" and h("write it up", {}) == "report"


# ---- planning -----------------------------------------------------------------------------------
async def test_proposal_stores_the_plan_as_rows_and_emits_it(users):
    pid = await project(users)
    rid, plan = await propose(users, pid)
    s = await steps(rid)
    run = await run_row(rid)
    assert run.status == "awaiting_plan_approval" and run.job_id is None and [x.tool for x in s] == [p.tool for p in plan.steps] and all(x.status == "pending" for x in s)
    async with session_scope() as db:
        from app.models.jobs import JobEvent

        ev = (await db.execute(select(JobEvent).where(JobEvent.kind == "agent.plan"))).scalars().all()
    assert ev and ev[0].payload["run_id"] == str(rid) and len(ev[0].payload["steps"]) == 5
    assert get_queue().depth("cpu") == 0  # nothing runs before approval


async def test_over_budget_plan_warns_and_cannot_be_approved_until_fixed(users):
    pid = await project(users)
    rid, plan = await propose(users, pid, budget=1)
    assert any("exceeds the budget" in w for w in plan.warnings)
    async with session_scope() as db:
        with pytest.raises(Invalid, match="over the budget"):
            await DiscoveryService(db).approve_plan(users["alice"], rid)
    await approve_and_get_run(users, rid, budget_cents=10_000)  # the user raises it
    assert (await run_row(rid)).budget_cents == 10_000


async def test_user_can_drop_steps_before_approval_and_a_run_needs_at_least_one(users):
    pid = await project(users)
    rid, _ = await propose(users, pid)
    await approve_and_get_run(users, rid, drop_steps=[4])
    assert [s.status for s in await steps(rid)] == ["pending", "pending", "pending", "skipped", "pending"]
    rid2, _ = await propose(users, pid)
    async with session_scope() as db:
        with pytest.raises(Invalid, match="every step"):
            await DiscoveryService(db).approve_plan(users["alice"], rid2, drop_steps=[1, 2, 3, 4, 5])


async def test_only_the_owner_can_touch_a_run_and_approval_is_one_time(users):
    pid = await project(users)
    rid, _ = await propose(users, pid)
    async with session_scope() as db:
        for who in ("bob", "eve"):
            with pytest.raises(NotFound):
                await DiscoveryService(db).approve_plan(users[who], rid)
    await approve_and_get_run(users, rid)
    async with session_scope() as db:
        with pytest.raises(Conflict):
            await DiscoveryService(db).approve_plan(users["alice"], rid)  # already running


# ---- the step loop -------------------------------------------------------------------------------
async def test_run_parks_at_an_approval_gate_and_costs_nothing_while_waiting(users):
    pid = await project(users)
    rid, _ = await propose(users, pid)
    await approve_and_get_run(users, rid)
    ex = FakeExecutor()
    assert await advance(rid, ex) == "parked"
    s = await steps(rid)
    run = await run_row(rid)
    assert ex.ran == [] and s[0].status == "waiting_approval" and run.status == "waiting_approval" and run.spent_cents == 0
    async with session_scope() as db:
        from app.models.jobs import JobEvent

        need = (await db.execute(select(JobEvent).where(JobEvent.kind == "agent.approval_needed"))).scalars().all()
    assert need[0].payload["what"] and need[0].payload["est"]["cents"] > 0 and need[0].payload["tool"] == "start_generation"


async def test_approving_a_step_records_who_and_when_and_unblocks(users):
    pid = await project(users)
    rid, _ = await propose(users, pid)
    await approve_and_get_run(users, rid)
    await advance(rid, FakeExecutor())
    sid = (await steps(rid))[0].id
    async with session_scope() as db:
        with pytest.raises(NotFound):
            await DiscoveryService(db).approve_step(users["eve"], sid)
        await DiscoveryService(db).approve_step(users["alice"], sid)
    s0 = (await steps(rid))[0]
    assert s0.approved_by == users["alice"] and s0.approved_at is not None and s0.status == "pending"
    async with session_scope() as db:
        with pytest.raises(Conflict):
            await DiscoveryService(db).approve_step(users["alice"], sid)  # not waiting any more
        acts = (await db.execute(select(AuditLog).where(AuditLog.entity_id == sid, AuditLog.action == "approve"))).scalars().all()
    assert len(acts) == 1 and acts[0].actor_id == users["alice"]


async def test_full_run_executes_in_order_records_costs_and_writes_the_report(users):
    pid = await project(users)
    rid, _ = await propose(users, pid)
    await approve_and_get_run(users, rid)
    ex = FakeExecutor()
    for _ in range(4):  # generation, shortlisting? no: gates stop at generation and docking
        out = await advance(rid, ex, fake_writer)
        if out == "finished":
            break
        for s in await steps(rid):
            if s.status == "waiting_approval":
                async with session_scope() as db:
                    await DiscoveryService(db).approve_step(users["alice"], s.id)
    run = await run_row(rid)
    assert out == "finished" and run.status == "finished" and run.report_id is not None
    assert ex.ran == ["start_generation", "filter_results", "save_to_project", "run_docking", "make_report"] and all(s.status == "done" for s in await steps(rid))
    assert run.spent_cents == sum(s.actual_cents for s in await steps(rid)) > 0
    async with session_scope() as db:
        assert (await db.execute(select(Report).where(Report.agent_run_id == rid))).scalar_one()


async def test_budget_cap_parks_the_run_and_it_never_silently_keeps_spending(users):
    pid = await project(users)
    rid, plan = await propose(users, pid, playbook="explain", smiles=["CCO"], budget=10_000)
    await approve_and_get_run(users, rid)
    async with session_scope() as db:  # the budget shrinks mid-run (or earlier steps cost more than planned)
        run = (await db.execute(select(AgentRun).where(AgentRun.id == rid))).scalar_one()
        run.spent_cents, run.budget_cents = 5, 5
        s = (await db.execute(select(AgentStep).where(AgentStep.agent_run_id == rid, AgentStep.step_no == 4))).scalar_one()
        s.est_cents = 50
        for x in (await db.execute(select(AgentStep).where(AgentStep.agent_run_id == rid, AgentStep.step_no < 4))).scalars():
            x.status = "done"
    ex = FakeExecutor()
    assert await advance(rid, ex) == "parked"
    run = await run_row(rid)
    assert run.status == "parked_budget" and ex.ran == [] and run.spent_cents == 5
    async with session_scope() as db:
        with pytest.raises(Invalid):
            await DiscoveryService(db).raise_budget(users["alice"], rid, 5)  # must be higher
        await DiscoveryService(db).raise_budget(users["alice"], rid, 500)
    assert (await run_row(rid)).status == "running" and await advance(rid, ex, fake_writer) == "finished"


async def test_a_job_step_parks_on_its_child_and_the_childs_completion_wakes_the_run(users, monkeypatch):
    pid = await project(users)
    rid, _ = await propose(users, pid, playbook="dock", pdb_id="1ABC", dock_top_k=2)
    await approve_and_get_run(users, rid)
    run = await run_row(rid)

    async def start_job(db, run_, step):
        child = await JobService(db).create(run_.user_id, "purge", {}, project_id=run_.project_id, defer_send=True)
        return StepOutcome("job", "docking 2 molecules", {"job_id": str(child.id)}, 0, child_job_id=child.id)

    ex = FakeExecutor({"run_docking": start_job})
    assert await advance(rid, ex) == "parked"  # stops at the docking gate first
    s0 = (await steps(rid))[0]
    assert s0.status == "waiting_approval"
    async with session_scope() as db:
        await DiscoveryService(db).approve_step(users["alice"], s0.id)
    assert await advance(rid, ex) == "parked"
    s0 = (await steps(rid))[0]
    assert s0.status == "waiting_job" and s0.child_job_id and (await run_row(rid)).spent_cents == s0.est_cents  # cost reserved while it runs
    # the child job finishes on a worker, which wakes the parent step and re-queues the run's own job
    async with session_scope() as db:
        await db.execute(Job.__table__.update().where(Job.id == run.job_id).values(status="parked"))
    runner = JobRunner(get_queue(), "cpu")
    get_queue()._msgs["cpu"].clear()  # the run's own (already consumed) message is gone
    await get_queue().send("cpu", {"job_id": str(s0.child_job_id), "kind": "purge"})
    monkeypatch.setitem(R_HANDLERS, "purge", lambda ctx: _ok({"done": True}))
    msg = await get_queue().receive("cpu", 0, visibility=10)
    assert await runner.handle(msg) == "succeeded"
    s0 = (await steps(rid))[0]
    assert s0.status == "done" and s0.result_ref["status"] == "succeeded"
    import asyncio

    await asyncio.sleep(0.05)
    assert (await _job(run.job_id)).status == "queued"  # woken, ready for a worker


async def test_no_progress_twice_ends_the_run_with_what_it_has(users):
    pid = await project(users)
    rid, _ = await propose(users, pid, playbook="explain", smiles=["CCO"], property="herg")
    await approve_and_get_run(users, rid)
    empty = StepOutcome("done", "nothing found", {}, 0, useful=False)
    ex = FakeExecutor({"predict_properties": empty, "compare_molecules": empty})
    assert await advance(rid, ex, fake_writer) == "finished"
    run = await run_row(rid)
    assert run.status == "finished" and run.report_id is not None and ex.ran == ["predict_properties", "compare_molecules"]  # stopped after two useless steps


async def test_a_failing_tool_fails_its_step_not_the_run(users):
    pid = await project(users)
    rid, _ = await propose(users, pid, playbook="explain", smiles=["CCO"])
    await approve_and_get_run(users, rid)

    async def explode(db, run, step):
        raise RuntimeError("PubChem is down")

    assert await advance(rid, FakeExecutor({"search_literature": explode}), fake_writer) == "finished"
    s = await steps(rid)
    failed = [x for x in s if x.status == "failed"]
    assert failed and "PubChem is down" in failed[0].summary


async def test_pause_resume_skip_and_stop(users):
    pid = await project(users)
    rid, _ = await propose(users, pid, playbook="explain", smiles=["CCO"])
    await approve_and_get_run(users, rid)
    async with session_scope() as db:
        await DiscoveryService(db).control(users["alice"], rid, "pause")
    ex = FakeExecutor()
    assert await advance(rid, ex) == "parked" and ex.ran == []
    async with session_scope() as db:
        await DiscoveryService(db).control(users["alice"], rid, "resume")
        with pytest.raises(Conflict):
            await DiscoveryService(db).control(users["alice"], rid, "resume")  # it is already running
        skipped = await DiscoveryService(db).skip_current(users["alice"], rid)
    assert skipped.step_no == 1 and (await steps(rid))[0].status == "skipped"
    async with session_scope() as db:
        await DiscoveryService(db).control(users["alice"], rid, "stop")
    assert (await run_row(rid)).status == "stopped" and await advance(rid, ex) == "stopped" and ex.ran == []
    async with session_scope() as db:
        run = await DiscoveryService(db).control(users["alice"], rid, "pause")
    assert run.status == "stopped"  # terminal states stay terminal


async def test_stopping_a_run_cancels_the_job_its_current_step_started(users):
    pid = await project(users)
    rid, _ = await propose(users, pid, playbook="dock", pdb_id="1ABC")
    await approve_and_get_run(users, rid)
    async with session_scope() as db:
        child = await JobService(db).create(users["alice"], "purge", {}, defer_send=True)
        s = (await db.execute(select(AgentStep).where(AgentStep.agent_run_id == rid, AgentStep.step_no == 1))).scalar_one()
        s.status, s.child_job_id = "waiting_job", child.id
        child_id = child.id
    async with session_scope() as db:
        await DiscoveryService(db).control(users["alice"], rid, "stop")
    assert (await _job(child_id)).status == "cancelled"


async def test_the_state_view_is_what_a_reconnect_resends(users):
    pid = await project(users)
    rid, _ = await propose(users, pid)
    await approve_and_get_run(users, rid)
    async with session_scope() as db:
        st = await DiscoveryService(db).state(users["alice"], rid)
        with pytest.raises(NotFound):
            await DiscoveryService(db).state(users["eve"], rid)
    assert st["status"] == "running" and st["budget_cents"] == 10_000 and [s["tool"] for s in st["steps"]][0] == "start_generation" and st["steps"][0]["needs_approval"]


# ---- the job that drives it ----------------------------------------------------------------------
async def test_agent_run_job_parks_without_holding_a_worker_and_is_resumed(users, monkeypatch):
    from app.jobs.handlers import agent_run as H

    pid = await project(users)
    rid, _ = await propose(users, pid)
    await approve_and_get_run(users, rid)
    run = await run_row(rid)
    monkeypatch.setattr(H, "RealExecutor", FakeExecutor)
    msg = await get_queue().receive("cpu", 0, visibility=30)
    assert msg.body["job_id"] == str(run.job_id)
    assert await JobRunner(get_queue(), "cpu").handle(msg) == "parked"  # stops at the generation gate
    assert (await _job(run.job_id)).status == "parked" and get_queue().depth("cpu") == 0
    async with session_scope() as db:
        await DiscoveryService(db).approve_step(users["alice"], (await steps(rid))[0].id)
    import asyncio

    await asyncio.sleep(0.05)
    assert (await _job(run.job_id)).status == "queued" and get_queue().depth("cpu") == 1  # approval woke it


# ---- helpers used above --------------------------------------------------------------------------
from app.jobs.runner import HANDLERS as R_HANDLERS  # noqa: E402


async def _ok(v):
    return v


async def _job(jid):
    async with session_scope() as db:
        return (await db.execute(select(Job).where(Job.id == jid))).scalar_one()
