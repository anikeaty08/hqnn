"""The agents' extended toolkit: workspace awareness, exact chemistry, public science databases (HTTP
faked), model insight, the agent's task list, and the per-answer trace."""

import json
import uuid

import pytest

from app.agents.context import AppContext
from app.agents.tool_impl import READ_IMPLS, safe_call
from app.agents.toolkit import IMPLS
from app.core.errors import Invalid, NotFound
from tests.conftest import auth
from tests.test_api import mkproject

pytest.importorskip("rdkit")
A, E = auth("alice"), auth("eve")


def ctx_for(user_id, project_id=None):
    return AppContext(user_id, uuid.UUID(project_id) if isinstance(project_id, str) else project_id)


# ---------------- registry -------------------------------------------------------------------------
def test_every_toolkit_tool_is_in_the_catalogue_and_runnable():
    from app.agents.catalog import TOOLS, ask_tool_names

    assert set(IMPLS) <= set(READ_IMPLS)
    for name in IMPLS:
        assert name in TOOLS and TOOLS[name].kind == "read" and not TOOLS[name].needs_approval({})
    assert set(IMPLS) <= set(ask_tool_names())  # Ask AI gets them all; none can write


# ---------------- workspace awareness --------------------------------------------------------------
async def test_overview_and_ranked_results_for_the_project(client, users):
    pid = await mkproject(client)
    for smi in ("CC(=O)Oc1ccccc1C(=O)O", "CCCCCCCCCCCCCCCC(=O)O", "c1ccccc1O"):
        r = await client.post("/predict", json={"smiles": smi, "project_id": pid}, headers=A)
        assert r.status_code == 200, r.text
    ctx = ctx_for(users["alice"], pid)
    ov = await IMPLS["get_project_overview"](ctx)
    assert ov["project"]["name"] == "Kinases" and ov["molecules_by_stage"]["screened"] == 3 and ov["prediction_runs"] == 3
    top = await IMPLS["query_results"](ctx, property="logp", order="desc", limit=2)
    assert [r["smiles"] for r in top["results"]][0] == "CCCCCCCCCCCCCCCC(=O)O" and len(top["results"]) == 2
    assert top["results"][0]["source"] == "rdkit" and top["results"][0]["value"] > top["results"][1]["value"]
    low = await IMPLS["query_results"](ctx, property="logp", order="asc", max_value=1.5)
    assert all(r["value"] <= 1.5 for r in low["results"]) and low["results"]
    none = await IMPLS["query_results"](ctx, property="herg")
    assert none["results"] == [] and "no molecule" in none["note"]
    with pytest.raises(NotFound):  # someone else's project looks absent
        await IMPLS["get_project_overview"](ctx_for(users["eve"]), project_id=pid)
    with pytest.raises(Invalid):
        await IMPLS["get_project_overview"](ctx_for(users["alice"]))  # no project in scope


async def test_job_result_is_read_trimmed_and_permission_checked(users):
    from app.core.db import session_scope
    from app.models.jobs import Job

    async with session_scope() as db:
        job = Job(owner_id=users["alice"], kind="batch_screen", queue="cpu", status="succeeded", progress_pct=100,
                  result={"rows": [{"smiles": "C" * (i + 1), "passed": True} for i in range(40)], "summary": {"n": 40}})  # fmt: skip
        db.add(job)
        await db.flush()
        jid = str(job.id)
    res = await IMPLS["get_job_result"](ctx_for(users["alice"]), job_id=jid)
    assert res["status"] == "succeeded" and len(res["result"]["rows"]) == 16 and res["result"]["rows"][-1] == "… 25 more"
    with pytest.raises(NotFound):
        await IMPLS["get_job_result"](ctx_for(users["eve"]), job_id=jid)


async def test_project_knowledge_search_returns_cited_passages(client, users):
    pid = await mkproject(client)
    await client.post(f"/projects/{pid}/knowledge", json={"title": "Assay", "content": "IC50 values were measured at 37 C in HEK293 cells."}, headers=A)
    ctx = ctx_for(users["alice"], pid)
    res = await IMPLS["search_project_knowledge"](ctx, query="assay temperature")
    assert res["passages"][0]["document"] == "Assay" and "37 C" in res["passages"][0]["text"]
    assert ctx.citations[-1] == {"kind": "platform", "id": "doc:Assay", "title": "Assay", "url": None}


# ---------------- exact chemistry ------------------------------------------------------------------
async def test_descriptors_constraints_and_standardisation(users):
    ctx = ctx_for(users["alice"])
    d = await IMPLS["compute_descriptors"](ctx, smiles=["CC(=O)Oc1ccccc1C(=O)O"])
    assert d["molecules"][0]["values"]["mol_weight"] == pytest.approx(180.159, abs=0.01) and "RDKit" in d["source"]
    ok = await IMPLS["check_constraints"](ctx, smiles="CC(=O)Oc1ccccc1C(=O)O", preset="Drug-like")
    assert ok["passed_hard"] and all(r["passed"] for r in ok["rules"]) and ok["explanation"] == "all constraints satisfied"
    big = await IMPLS["check_constraints"](ctx, smiles="CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC", preset="Drug-like")
    assert not big["passed_hard"] and "logp" in big["explanation"]
    with pytest.raises(Invalid):
        await IMPLS["check_constraints"](ctx, smiles="CCO")
    salt = await IMPLS["standardize_molecule"](ctx, smiles="CC(=O)Oc1ccccc1C(=O)[O-].[Na+]")
    assert salt["ok"] and salt["smiles"] == "CC(=O)Oc1ccccc1C(=O)O" and salt["changed"] and salt["fragments_in_input"] == 2
    bad = await IMPLS["standardize_molecule"](ctx, smiles="C1CC")
    assert not bad["ok"] and bad["error"] == "unparseable"


async def test_substructure_and_similarity_search(client, users):
    ctx = ctx_for(users["alice"])
    sub = await IMPLS["substructure_search"](ctx, smarts="c1ccccc1C(=O)O", scope="approved_drugs")
    assert sub["matches"] >= 1 and any(r["name"] == "acetylsalicylic acid" for r in sub["results"])
    sim = await IMPLS["similarity_search"](ctx, smiles="CC(=O)Oc1ccccc1C(=O)O", scope="approved_drugs", k=3)
    assert sim["results"][0]["name"] == "acetylsalicylic acid" and sim["results"][0]["similarity"] == 1.0
    with pytest.raises(Invalid):
        await IMPLS["substructure_search"](ctx, smarts="c1ccccc1", scope="project")  # no project in scope
    with pytest.raises(Invalid):
        await IMPLS["substructure_search"](ctx, smarts="[[", scope="approved_drugs")


# ---------------- public databases (HTTP faked) ----------------------------------------------------
class FakeResponse:
    def __init__(self, data, status=200):
        self._d, self.status_code = data, status

    def json(self):
        return self._d


def fake_http(monkeypatch, routes):
    calls = []

    async def request(method, url, **kw):
        calls.append(url)
        for frag, data in routes.items():
            if frag in url:
                return FakeResponse(data)
        return FakeResponse({}, 404)

    monkeypatch.setattr("app.agents.toolkit.databases.request", request)
    return calls


async def test_chembl_bioactivity_is_parsed_cited_and_cached(users, monkeypatch):
    calls = fake_http(monkeypatch, {
        "/target/search.json": {"targets": [{"target_chembl_id": "CHEMBL3297642", "pref_name": "Beta-secretase 1", "organism": "Cricetulus griseus", "target_type": "SINGLE PROTEIN"},
                                            {"target_chembl_id": "CHEMBL4822", "pref_name": "Beta-secretase 1", "organism": "Homo sapiens", "target_type": "SINGLE PROTEIN"}]},
        "/activity.json": {"page_meta": {"total_count": 15255}, "activities": [{"molecule_chembl_id": "CHEMBL3982593", "molecule_pref_name": None, "canonical_smiles": "CC",
                                                                                "standard_type": "IC50", "standard_value": "0.011", "standard_units": "nM", "pchembl_value": "10.96", "document_chembl_id": "CHEMBL3886565"}]},
    })  # fmt: skip
    ctx = ctx_for(users["alice"])
    res = await IMPLS["chembl_bioactivity"](ctx, target="BACE1")
    assert res["target_chembl_id"] == "CHEMBL4822" and res["organism"] == "Homo sapiens"  # the human target, not the hamster one
    assert res["activities"][0]["pchembl"] == "10.96" and res["label"].startswith("UNTRUSTED")
    assert ctx.citations[-1]["url"].endswith("CHEMBL4822/")
    n = len(calls)
    await IMPLS["chembl_bioactivity"](ctx, target="bace1")
    assert len(calls) == n  # second time from the cache


async def test_uniprot_pdb_and_pubmed(users, monkeypatch):
    fake_http(monkeypatch, {
        "rest.uniprot.org": {"results": [{"primaryAccession": "P56817", "proteinDescription": {"recommendedName": {"fullName": {"value": "Beta-secretase 1"}}},
                                          "genes": [{"geneName": {"value": "BACE1"}}], "organism": {"scientificName": "Homo sapiens"}, "sequence": {"length": 501},
                                          "comments": [{"commentType": "FUNCTION", "texts": [{"value": "Responsible for the proteolytic processing of APP."}]}]}]},
        "search.rcsb.org": {"total_count": 431, "result_set": [{"identifier": "7MYI"}]},
        "data.rcsb.org/rest/v1/core/entry/7MYI": {"struct": {"title": "BACE-1 in complex with compound #6"}, "rcsb_entry_info": {"resolution_combined": [1.25]},
                                                  "exptl": [{"method": "X-RAY DIFFRACTION"}], "rcsb_accession_info": {"initial_release_date": "2021-07-21T00:00:00Z"}},
        "esearch.fcgi": {"esearchresult": {"count": "15", "idlist": ["35059126"]}},
        "esummary.fcgi": {"result": {"35059126": {"title": "A Brain-Penetrant BACE1 Inhibitor", "fulljournalname": "ACS medicinal chemistry letters", "pubdate": "2022 Jan 13",
                                                  "authors": [{"name": "Peschiulli A"}]}}},
    })  # fmt: skip
    ctx = ctx_for(users["alice"])
    u = await IMPLS["uniprot_target"](ctx, query="BACE1")
    assert u["entries"][0]["accession"] == "P56817" and u["entries"][0]["length"] == 501 and "APP" in u["entries"][0]["function"]
    p = await IMPLS["pdb_structures"](ctx, uniprot_accession="P56817")
    assert p["total"] == 431 and p["entries"][0] == {"pdb_id": "7MYI", "title": "BACE-1 in complex with compound #6", "resolution": 1.25,
                                                      "method": "X-RAY DIFFRACTION", "released": "2021-07-21"}  # fmt: skip
    m = await IMPLS["pubmed_search"](ctx, query="BACE1 inhibitor hERG")
    assert m["papers"][0]["pmid"] == "35059126" and m["papers"][0]["year"] == "2022"
    assert {"kind": "literature", "id": "PMID:35059126"}.items() <= ctx.citations[-1].items()
    with pytest.raises(Invalid):  # an unpublished structure never leaves the platform
        await IMPLS["pubmed_search"](ctx, query="CC(=O)Oc1ccccc1C(=O)OCCNC(=O)c1ccccc1 toxicity")
    with pytest.raises(Invalid):
        await IMPLS["pdb_structures"](ctx, uniprot_accession="not-an-accession")


async def test_a_database_outage_comes_back_as_data_not_a_crash(users, monkeypatch):
    async def down(method, url, **kw):
        from app.core.errors import Upstream

        raise Upstream("ChEMBL failed after 4 attempts (ConnectTimeout)")

    monkeypatch.setattr("app.agents.toolkit.databases.request", down)
    ctx = ctx_for(users["alice"])
    res = await safe_call(ctx, "chembl_bioactivity", {"target": "EGFR"})
    assert res["error"] == "upstream_error" and ctx.tool_log[-1]["ok"] is False and ctx.tool_log[-1]["ms"] >= 0


# ---------------- model insight ---------------------------------------------------------------------
async def test_model_card_without_and_with_a_production_model(users, tmp_path, monkeypatch, prepared):
    pytest.importorskip("torch"), pytest.importorskip("pennylane")
    from app.agents.toolkit import insight
    from app.ml.circuit import CircuitConfig
    from app.ml.fit import fit_ensemble
    from app.ml.model import ModelConfig
    from app.ml.registry import Registry
    from app.ml.train import TrainConfig

    reg = Registry(tmp_path)
    monkeypatch.setattr(insight, "_registry", lambda: reg)
    none = await IMPLS["get_model_card"](ctx_for(users["alice"]))
    assert none["available"] is False
    v = fit_ensemble(prepared, reg, "hqnn", ModelConfig(in_features=0, circuit=CircuitConfig(n_qubits=4)), TrainConfig(epochs=2, batch_size=32), n_members=1)
    reg.promote("hqnn", v)
    card = await IMPLS["get_model_card"](ctx_for(users["alice"]))
    assert card["available"] and card["version"] == v and card["ensemble_members"] == 1 and "scaffold" in card["split"]
    one = await IMPLS["get_model_card"](ctx_for(users["alice"]), property="solubility_logs")
    assert set(one["test_metrics"]["solubility_logs"]) >= {"rmse", "r2"}
    with pytest.raises(Invalid):
        await IMPLS["get_model_card"](ctx_for(users["alice"]), property="nope")


# ---------------- the agent's task list and the per-answer trace ------------------------------------
async def test_update_plan_validates_and_streams():
    events = []

    async def emit(kind, payload):
        events.append((kind, payload))

    ctx = AppContext(uuid.uuid4())
    ctx.emit = emit
    res = await IMPLS["update_plan"](ctx, items=[{"text": "Look up the target", "status": "done"}, {"text": "Find known binders", "status": "doing"}, {"text": "Compare"}])
    assert res["remaining"] == ["Find known binders", "Compare"] and events == [("chat.plan", {"items": ctx.plan})]
    for bad in ([], [{"text": ""}], [{"text": "a", "status": "doing"}, {"text": "b", "status": "doing"}], [{"text": "a", "status": "later"}]):
        with pytest.raises(Invalid):
            await IMPLS["update_plan"](ctx, items=bad)


async def test_a_turn_streams_its_plan_and_stores_a_trace_of_every_tool_call(client, users):
    from app.agents.ask import AskService
    from tests.test_ask import FakeRunner, answer

    plan1 = [{"text": "Compute descriptors", "status": "doing"}, {"text": "Answer", "status": "pending"}]
    plan2 = [{"text": "Compute descriptors", "status": "done"}, {"text": "Answer", "status": "doing"}]

    def tool(ctx):
        ctx.tool_results.append(json.dumps({"logp": 1.31}))
        ctx.tool_log.append({"tool": "compute_descriptors", "args": {"smiles": ["CCO"]}, "detail": "CCO", "result": "done", "ok": True, "ms": 12})
        return ("tool_call", {"tool": "compute_descriptors"})

    runner = FakeRunner([("plan", plan1), tool, ("plan", plan2), ("final", answer("The LogP is 1.31."))])
    frames = []

    async def out(f):
        frames.append(f)

    await AskService(runner).send(users["alice"], "What is the LogP of ethanol?", None, None, None, out)
    assert [f["items"] for f in frames if f["type"] == "chat.plan"] == [plan1, plan2]
    done = frames[-1]
    assert done["steps"][0] == {"kind": "plan", "items": plan2}  # one plan step, updated in place
    assert done["steps"][1] == {"kind": "tool", "tool": "compute_descriptors", "detail": "CCO", "result": "done", "ms": 12}
    trace = (await client.get(f"/chat/messages/{done['message_id']}/trace", headers=A)).json()
    assert trace["calls"] == [{"tool": "compute_descriptors", "args": {"smiles": ["CCO"]}, "status": "done", "result": {"summary": "done", "detail": "CCO"}, "duration_ms": 12}]
    assert trace["tool_ms_total"] == 12
    assert (await client.get(f"/chat/messages/{done['message_id']}/trace", headers=E)).status_code == 404


async def test_every_molecule_of_a_project_is_reachable_page_by_page_and_screening_takes_a_stage(client, users):
    from app.agents.actions import ACTIONS
    from app.core.db import session_scope
    from app.services.molecules import MoleculeService

    pid = await mkproject(client)
    smiles = ["C" * (i + 2) + "O" for i in range(7)]
    async with session_scope() as db:
        for s in smiles:
            m = await MoleculeService(db).get_or_create(s)
            await MoleculeService(db).add_to_project(uuid.UUID(pid), m.id, users["alice"])
    c = ctx_for(users["alice"], pid)
    seen, off = [], 0
    while True:
        page = await IMPLS["list_project_molecules"](c, stage="new", offset=off, limit=3)
        seen += [m["smiles"] for m in page["molecules"]]
        if "next_offset" not in page:
            break
        off = page["next_offset"]
    assert page["total"] == 7 and len(seen) == 7 and len(set(seen)) == 7  # nothing cut off, nothing twice
    res = await ACTIONS["screen_molecules"](c, stage="new")
    assert res["screened"] == 7 and "remaining" not in res
    with pytest.raises(Invalid):
        await ACTIONS["screen_molecules"](c)
