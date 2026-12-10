import uuid

import pytest

from app.agents.actions import ACTIONS
from app.agents.context import AppContext
from app.agents.gate import ACTION_TOOLS
from app.agents.project_context import build_project_context
from app.config import get_settings
from app.core.db import session_scope
from app.services.quantum import LabConfig, QuantumService
from app.services.quantum.promotion import is_platform_admin
from tests.phases.helpers import ALICE, ASPIRIN, EVE, add, project


def ctx(user_id, pid) -> AppContext:
    return AppContext(user_id=user_id, project_id=uuid.UUID(pid), session_id=uuid.uuid4())


def test_every_action_is_gated():
    assert set(ACTIONS) == set(ACTION_TOOLS)


def test_only_listed_admins_may_promote_on_a_server(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "app_env", "production")
    monkeypatch.setattr(s, "platform_admin_emails", "")
    assert not is_platform_admin("anyone@x.test")
    monkeypatch.setattr(s, "platform_admin_emails", "Owner@x.test, b@x.test")
    assert is_platform_admin("owner@x.test") and not is_platform_admin("eve@x.test")


async def test_runs_and_sweeps_are_named_and_listed(client, users):
    pid = await project(client)
    async with session_scope() as db:
        lab = QuantumService(db)
        await lab.start(users["alice"], uuid.UUID(pid), LabConfig("herg", qubits=2, name="first try", focus=True))
        await lab.create_sweep(users["alice"], uuid.UUID(pid), LabConfig("herg", qubits=2, name="depth"), "layers", [1, 2], 1)
    runs = (await client.get("/quantum/runs", params={"project_id": pid}, headers=ALICE)).json()
    assert "first try" in [r["name"] for r in runs] and all(r["status"] for r in runs)
    sweeps = (await client.get("/quantum/sweeps", params={"project_id": pid}, headers=ALICE)).json()
    assert [s["name"] for s in sweeps] == ["depth"]


async def test_a_run_keeps_notes_and_a_name_independently(client, users):
    pid = await project(client)
    async with session_scope() as db:
        run, _ = await QuantumService(db).start(users["alice"], uuid.UUID(pid), LabConfig("herg", qubits=2, name="first try", focus=True))
        url = f"/quantum/runs/{run.id}"
    assert (await client.patch(url, json={"notes": "ring beat linear"}, headers=ALICE)).status_code == 200
    got = (await client.get(url, headers=ALICE)).json()
    assert (got["name"], got["notes"]) == ("first try", "ring beat linear")
    await client.patch(url, json={"name": "baseline"}, headers=ALICE)
    row = (await client.get("/quantum/runs", params={"project_id": pid}, headers=ALICE)).json()[0]
    assert (row["name"], row["notes"]) == ("baseline", "ring beat linear")
    assert (await client.patch(url, json={"notes": "x"}, headers=EVE)).status_code == 404


async def test_the_agent_saves_decisions_and_reads_them_back(client, users):
    pid = await project(client)
    await add(client, pid, name="aspirin")
    c = ctx(users["alice"], pid)
    await ACTIONS["set_project_goal"](c, goal="an oral painkiller")
    await ACTIONS["decide_molecule"](c, smiles=ASPIRIN, decision="drop", reason="too irritating")
    async with session_scope() as db:
        context = await build_project_context(db, users["alice"], uuid.UUID(pid), "why did we drop it?")
    text = context.as_instructions()
    assert "an oral painkiller" in text and "too irritating" in text and "aspirin" in text


async def test_the_agent_context_stays_inside_its_project(client, users):
    one, two = await project(client, name="one"), await project(client, name="two")
    await add(client, two, name="SECRET-FROM-TWO")
    async with session_scope() as db:
        context = await build_project_context(db, users["alice"], uuid.UUID(one), "what is here?")
    assert "SECRET-FROM-TWO" not in context.as_instructions()
    from app.core.errors import NotFound

    with pytest.raises(NotFound):
        async with session_scope() as db:
            await build_project_context(db, users["eve"], uuid.UUID(one), "x")
