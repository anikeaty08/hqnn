"""The chat agent's permission gate: which mode may run which action, and who is even shown the action tools."""

import uuid

import pytest

from app.agents import actions, gate
from app.agents.context import AppContext

ARGS = {"seed_smiles": "CC(=O)Oc1ccccc1C(=O)O", "count": 50}


def test_reads_are_never_gated():
    for mode in (None, "normal", "plan", "auto"):
        assert gate.decide(mode, "predict_properties", {}, []) == "run"


@pytest.mark.parametrize("mode,expected", [(None, "ask"), ("plan", "ask"), ("normal", "ask"), ("auto", "run"), ("bogus", "ask")])
def test_an_unapproved_action(mode, expected):
    assert gate.decide(mode, "generate_candidates", ARGS, []) == expected


def test_an_approval_covers_exactly_what_was_shown():
    ok = [gate.fingerprint("generate_candidates", ARGS)]
    assert gate.decide("normal", "generate_candidates", ARGS, ok) == "run"
    assert gate.decide("normal", "generate_candidates", {**ARGS, "count": 500}, ok) == "ask"  # different arguments: not approved
    assert gate.decide("normal", "dock_molecules", ARGS, ok) == "ask"  # a different tool: not approved
    assert gate.decide("plan", "generate_candidates", ARGS, ok) == "ask"  # approvals mean nothing in plan mode


def test_only_normal_and_auto_are_offered_action_tools():
    assert gate.offered_actions(None) == frozenset()
    assert gate.offered_actions("plan") == frozenset()
    assert gate.offered_actions("normal") == gate.ACTION_TOOLS == gate.offered_actions("auto")


def test_the_toolset_by_mode():
    from app.agents.graph.runner import toolset

    names = lambda mode: set(toolset(mode))  # noqa: E731
    assert not names(None) & gate.ACTION_TOOLS
    assert not names("plan") & gate.ACTION_TOOLS
    assert names("normal") >= gate.ACTION_TOOLS and names("auto") >= gate.ACTION_TOOLS
    assert "ask_user" not in names(None) and all("ask_user" in names(m) for m in ("normal", "plan"))  # questions in normal and plan mode
    assert "ask_user" not in names("auto")  # auto decides and carries on; it does not stop to ask


async def _run(mode, approved, monkeypatch):
    from app.agents.agent_tools import act_call

    started = []

    async def fake(ctx, **kw):
        started.append(kw)
        return {"status": "started", "job_id": "j1"}

    monkeypatch.setitem(actions.ACTIONS, "generate_candidates", fake)
    events = []

    async def emit(kind, payload):
        events.append((kind, payload))

    ctx = AppContext(uuid.uuid4(), uuid.uuid4(), agent_mode=mode)
    ctx.approved = approved
    ctx.emit = emit
    res = await act_call(ctx, "generate_candidates", ARGS)
    return res, started, events, ctx


async def test_normal_mode_asks_and_does_not_run(monkeypatch):
    res, started, events, ctx = await _run("normal", [], monkeypatch)
    assert res["status"] == "awaiting_approval" and not started
    assert events and events[0][0] == "chat.approval" and events[0][1]["tool"] == "generate_candidates"
    assert events[0][1]["full_args"] == ARGS  # the card carries exactly what an approval will cover


async def test_normal_mode_runs_once_approved(monkeypatch):
    res, started, events, ctx = await _run("normal", [gate.fingerprint("generate_candidates", ARGS)], monkeypatch)
    assert res["status"] == "started" and started == [ARGS] and [k for k, _ in events] == ["chat.job"]  # runs, no card; the chat is told which job to follow
    assert events[0][1]["job_id"] == "j1"


async def test_auto_mode_runs_without_asking(monkeypatch):
    res, started, events, _ = await _run("auto", [], monkeypatch)
    assert res["status"] == "started" and started and not [k for k, _ in events if k == "chat.approval"]


async def test_plan_mode_never_runs_even_if_called(monkeypatch):
    res, started, _, _ = await _run("plan", [gate.fingerprint("generate_candidates", ARGS)], monkeypatch)
    assert res["status"] == "awaiting_approval" and not started


async def test_an_action_needs_a_project():
    ctx = AppContext(uuid.uuid4(), None, agent_mode="auto")
    from app.agents.agent_tools import act_call

    res = await act_call(ctx, "save_to_project", {"smiles": ["CCO"], "stage": "shortlisted"})
    assert res["error"] == "invalid"


async def test_ask_user_shows_a_question_with_tappable_options():
    from app.agents.agent_tools import ask

    events = []

    async def emit(kind, payload):
        events.append((kind, payload))

    ctx = AppContext(uuid.uuid4(), uuid.uuid4(), agent_mode="plan")
    ctx.emit = emit
    out = await ask(ctx, "Which constraints?", ["Oral drug", "CNS-active", "", "Drug-like"])
    assert out["status"] == "asked" and events == [("chat.question", {"question": "Which constraints?", "options": ["Oral drug", "CNS-active", "Drug-like"]})]
    assert (await ask(ctx, "Which?", ["only one"]))["error"] == "bad_arguments"


async def test_the_agent_creates_the_built_in_constraint_sets_when_a_project_has_none(users):
    from app.core.db import session_scope
    from app.services.projects import ProjectService

    async with session_scope() as db:
        p = await ProjectService(db).create(users["alice"], "P")
        ctx = AppContext(users["alice"], p.id, agent_mode="auto")
        _, name = await actions._constraint_set(db, ctx, p.id, None, None)
        assert name == "Oral drug"  # the sensible default, not whichever sorts first
        _, named = await actions._constraint_set(db, ctx, p.id, None, "cns-active")
        assert named == "CNS-active"
        _, fallback = await actions._constraint_set(db, ctx, p.id, None, "no such set")
        assert fallback == "Oral drug"


async def test_the_new_actions_are_gated_and_offered_only_in_normal_and_auto():
    for tool in ("screen_molecules", "train_quantum_model", "write_report"):
        assert tool in gate.ACTION_TOOLS and gate.decide("normal", tool, {}, []) == "ask" and gate.decide("auto", tool, {}, []) == "run"
        assert gate.decide("plan", tool, {}, []) == "ask"


async def test_train_quantum_model_always_uses_the_simulator(users, monkeypatch):
    from app.core.db import session_scope
    from app.services.projects import ProjectService
    from app.services import quantum

    seen = {}

    async def fake_start(self, user_id, project_id, cfg, sweep=None):
        seen["cfg"] = cfg
        return type("R", (), {"id": uuid.uuid4()})(), type("J", (), {"id": uuid.uuid4()})()

    monkeypatch.setattr(quantum.QuantumService, "start", fake_start)
    async with session_scope() as db:
        p = await ProjectService(db).create(users["alice"], "P")
    ctx = AppContext(users["alice"], p.id, agent_mode="auto")
    res = await actions.train_quantum_model(ctx, "logS", qubits=99, layers=99, epochs=9999)
    assert res["status"] == "started" and res["job_id"]
    cfg = seen["cfg"]
    assert cfg.backend == "simulator" and cfg.qubits == 12 and cfg.layers == 16 and cfg.epochs == 300  # clamped; never real hardware


async def test_write_report_saves_a_pdf_to_the_project(users):
    from app.core.db import session_scope
    from app.models.support import Report
    from app.services.projects import ProjectService
    from sqlalchemy import select

    async with session_scope() as db:
        p = await ProjectService(db).create(users["alice"], "P")
    ctx = AppContext(users["alice"], p.id, agent_mode="auto")
    res = await actions.write_report(ctx, "Aspirin analogues", "Looked at five analogues.", [{"summary": "Fosfosal logS -1.39", "tool": "predict", "facts": {"logS": "-1.39"}}])
    assert res["status"] == "done"
    async with session_scope() as db:
        rep = (await db.execute(select(Report).where(Report.project_id == p.id))).scalar_one()
    assert rep.title == "Aspirin analogues" and rep.pdf_s3_uri and rep.content["findings"][0]["facts"] == {"logS": "-1.39"}
    with pytest.raises(Exception):
        await actions.write_report(ctx, "Empty", "", [])


def test_plan_mode_only_owes_a_task_list_for_a_real_task():
    from app.agents.ask import wants_a_plan

    assert wants_a_plan("Find 5 candidates similar to aspirin with better solubility")
    assert wants_a_plan("generate analogues of aspirin and dock the best 3")
    assert not wants_a_plan("hii") and not wants_a_plan("what is logP?") and not wants_a_plan("thanks, that helps")
