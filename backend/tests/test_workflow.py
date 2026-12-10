"""The workflow graph, run against a fake of the platform: every step in order, saved after each, a failed step skipped, a stop honoured."""

import pytest

pytest.importorskip("langgraph")

from app.core.db import session_scope  # noqa: E402
from app.models.workflow import WorkflowRun  # noqa: E402
from app.workflow import graph, store, summary  # noqa: E402
from app.workflow.steps import IDS, new_state  # noqa: E402
from tests.test_api import mkproject  # noqa: E402


class FakeOps:
    def __init__(self, fail=None, stop_after=None):
        self.fail, self.posted, self.marked, self.decided, self.calls = fail or set(), [], [], [], []
        self.goal = None

    async def project_goal(self):
        return self.goal

    async def set_goal(self, goal):
        self.goal = goal
        self.calls.append("goal")

    async def smiles_of(self, name):
        if "smiles_of" in self.fail:
            raise RuntimeError("PubChem is down")
        return "CCO"

    async def find_structure(self, query):
        return "1FKN"

    async def add_seed(self, smiles, name):
        self.calls.append(f"seed:{name}")

    async def generate(self, seed, constraints, count):
        self.calls.append("generate")
        return "job-gen"

    async def wait(self, job_id):
        if job_id == "job-gen":
            return {"status": "succeeded", "result": {"n_candidates": 30, "n_passed": 20}, "error": None}
        return {"status": "succeeded", "result": {"solved": job_id.endswith("1"), "n_routes": 2}, "error": None}

    async def screen_new(self, constraints):
        self.calls.append("screen")
        if "screen" in self.fail:
            raise RuntimeError("scorer unavailable")
        return [{"smiles": f"C{'C' * i}O", "passed": i % 3 != 0, "score": i / 10, "values": {"mol_weight": 100 + 20 * i, "qed_exact": 0.5}} for i in range(1, 21)]

    async def mark(self, smiles, stage):
        self.marked.append((stage, list(smiles)))

    async def dock(self, pdb_id, top_k):
        self.calls.append(f"dock:{pdb_id}")
        return "job-dock"

    async def dock_scores(self, job_id):
        return [{"smiles": s, "score": -9.0 + i} for i, s in enumerate(self.marked[-1][1][:5])]

    async def route(self, smiles):
        return f"job-route-{len(self.calls)}{len(smiles) % 2}"

    async def decide(self, smiles, decision, reason):
        self.decided.append((smiles, decision, reason))

    async def post(self, text):
        self.posted.append(text)


async def _run(users, client, ops, params=None):
    pid = await mkproject(client)
    import uuid

    s = new_state(params or {"goal": "find brain-penetrant BACE-1 inhibitors", "seed_name": "verubecestat", "target": "BACE-1", "constraints": "CNS-active"})
    rid = await store.create(uuid.UUID(pid), users["alice"], None, s)
    return rid, await graph.execute(ops, rid, s)


async def test_all_seven_steps_run_in_order_and_the_summary_is_posted(users, client):
    ops = FakeOps()
    rid, s = await _run(users, client, ops)
    assert [s["steps"][i]["status"] for i in IDS] == ["done"] * 7
    assert ops.calls[:4] == ["goal", "seed:verubecestat", "generate", "screen"] and "dock:1FKN" in ops.calls
    assert len(ops.marked[0][1]) == 8 and ops.marked[0][0] == "shortlisted"  # the best 8 of the 13 that passed
    assert len(ops.decided) == 3 and all(d[1] == "keep" for d in ops.decided)
    assert len(ops.posted) == 1 and "has finished" in ops.posted[0] and "| Molecule |" in ops.posted[0]
    async with session_scope() as db:
        run = await db.get(WorkflowRun, rid)
    assert run.status == "done" and run.state["data"]["pdb_id"] == "1FKN"


async def test_a_failing_step_is_skipped_and_the_rest_of_the_run_says_why(users, client):
    ops = FakeOps(fail={"screen"})
    rid, s = await _run(users, client, ops)
    assert s["steps"]["check"]["status"] == "failed" and s["steps"]["shortlist"]["status"] == "skipped" and s["steps"]["dock"]["status"] == "skipped"
    assert "No molecule was kept" in ops.posted[0] and "What did not work" in ops.posted[0]


async def test_a_failed_seed_lookup_does_not_stop_generation(users, client):
    ops = FakeOps(fail={"smiles_of"})
    rid, s = await _run(users, client, ops)
    assert s["steps"]["add"]["status"] == "done" and "generated without a seed" in s["steps"]["add"]["note"]


async def test_a_stop_request_ends_the_run_after_the_current_step(users, client):
    import uuid

    pid = await mkproject(client)
    s = new_state({"goal": "g"})
    rid = await store.create(uuid.UUID(pid), users["alice"], None, s)
    assert await store.request_stop(rid, users["alice"]) and not await store.request_stop(rid, users["bob"])
    ops = FakeOps()
    out = await graph.execute(ops, rid, s)
    assert out["stopped"] and out["steps"]["goal"]["status"] == "pending" and "was stopped" in ops.posted[0]
    async with session_scope() as db:
        assert (await db.get(WorkflowRun, rid)).status == "cancelled"


def test_the_summary_never_invents_numbers():
    s = new_state({})
    s["data"] = {"kept": ["CCO"], "shortlist": [{"smiles": "CCO", "score": 0.5}], "docked": [{"smiles": "CCO", "score": -8.2}], "routes": {"CCO": {"solved": True}}}
    text = summary.write(s)
    assert "0.50" in text and "-8.2" in text and "found" in text


async def test_the_shortlist_skips_fragments_when_there_are_enough_lead_sized_molecules(users, client):
    ops = FakeOps()
    rid, s = await _run(users, client, ops)
    weights = {r["smiles"]: r["values"]["mol_weight"] for r in s["data"]["screened"]}
    assert all(weights[r["smiles"]] >= 250 for r in s["data"]["shortlist"])


async def test_a_brain_goal_leaves_carboxylic_acids_off_the_shortlist():
    from app.workflow import nodes

    rows = [{"smiles": "O=C(O)c1ccccc1F", "passed": True, "score": 1.0, "values": {"mol_weight": 300, "qed_exact": 0.9}} for _ in range(1)]
    rows += [{"smiles": f"c1ccccc1N{'C' * n}", "passed": True, "score": 0.9, "values": {"mol_weight": 300, "qed_exact": 0.5}} for n in range(1, 10)]
    marked = []

    class Ops:
        async def mark(self, smiles, stage):
            marked.extend(smiles)

    state = new_state({"goal": "brain-penetrant inhibitors for Alzheimer's", "constraints": "CNS-active"})
    state["data"]["screened"] = rows
    await nodes.shortlist(Ops(), state, lambda: None)
    assert "O=C(O)c1ccccc1F" not in marked and len(marked) == 8
    state2 = new_state({"goal": "a general oral drug", "constraints": "Oral drug"})  # no brain goal: the acid is the best score and stays
    state2["data"]["screened"] = rows
    marked.clear()
    await nodes.shortlist(Ops(), state2, lambda: None)
    assert "O=C(O)c1ccccc1F" in marked
