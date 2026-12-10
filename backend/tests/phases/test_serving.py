import json
from types import SimpleNamespace

import pytest

from app.chem.limits import dock_refusal
from app.core.errors import Invalid
from app.generation.dedupe import best_per_molecule
from app.ml.serving import catalog
from app.ml.serving.meaning import read_yes_no
from app.ml.serving.size_domain import check_size
from app.ml.serving.sync import publish_pointer, refresh
from app.services.quantum.verdict import run_verdict
from app.services.report.verdict import verdict
from app.services.report.view import prediction_entry
from tests.phases.helpers import ALICE, add, project

PEPTIDE = "NCC(=O)" * 30 + "O"  # 30 glycines: far past what the models or docking handle


def test_size_lowers_trust():
    assert check_size(320, 325, 867).level == "typical"
    large, beyond = check_size(700, 325, 867), check_size(1500, 325, 867)
    assert (large.level, beyond.level) == ("large", "beyond") and beyond.confidence_cap < large.confidence_cap < 1
    assert "do not rely" in beyond.message


def test_the_same_number_means_different_things():
    assert read_yes_no("herg", 0.9)[1] == "bad" and read_yes_no("hia", 0.9)[1] == "good"
    assert read_yes_no("bbb", 0.9)[1] == "neutral" and read_yes_no("herg", 0.5) == ("Borderline", "unsure")


def test_verdict_refuses_to_judge_what_it_cannot():
    p = {"herg": prediction_entry("herg", 0.95, 0.9), "dili": prediction_entry("dili", 0.9, 0.9)}
    assert verdict(p, True, "typical", None)["level"] == "concern"
    assert verdict(p, False, "beyond", None)["level"] == "uncertain"


def test_lab_verdict_names_the_winner_and_warns_on_one_seed():
    m = {"quantum": {"primary": 0.80, "n_members": 1}, "classical": {"primary": 0.90}, "primary_metric": "roc_auc", "higher_is_better": True}
    v = run_verdict(m)
    assert v["winner"] == "classical" and "seed" in v["caution"]
    assert run_verdict({**m, "higher_is_better": False})["winner"] == "quantum"


def test_duplicate_candidates_keep_the_best_one():
    c = lambda score, ok=True: SimpleNamespace(passed_hard=ok, adjusted_score=score)
    pairs = [(c(0.2), 1), (c(0.9), 2), (c(0.8), 1), (c(0.99, False), 2)]
    assert [(x.adjusted_score, m) for x, m in best_per_molecule(pairs)] == [(0.9, 2), (0.8, 1)]


def test_large_molecules_are_refused_for_docking_with_a_reason():
    assert dock_refusal("CCO") is None
    assert "too large to dock" in dock_refusal(PEPTIDE)


async def test_a_large_molecule_is_handled_end_to_end(client, users):
    report = (await client.post("/predict", json={"smiles": PEPTIDE}, headers=ALICE)).json()
    assert report["computed"]["values"]["mol_weight"] > 1000 and report["molecule_id"]
    pid = await project(client)
    mid = await add(client, pid, PEPTIDE)
    docking = await client.post("/docking", json={"project_id": pid, "molecule_ids": [mid], "pdb_id": "3PTB"}, headers=ALICE)
    assert docking.status_code == 422 and "too large" in docking.text
    shown = await client.get("/molecules/3d", params={"smiles": "C" * 450}, headers=ALICE)
    assert shown.status_code == 422 and "too large to show" in shown.text


async def test_a_published_model_appears_on_every_server(tmp_path, monkeypatch):
    from app.clients.storage import LocalStorage

    store = {}

    class Memory(LocalStorage):
        def __init__(self):
            pass

        async def exists(self, key):
            return key in store

        async def get(self, key):
            return store[key]

        async def put(self, key, data, content_type=None):
            store[key] = data
            return key

    storage = Memory()
    store["models/catalog.json"] = json.dumps([{"id": "extended", "name": "Extended", "description": "", "quantum": "hqnn-ext"}]).encode()
    store["models/hqnn-ext/v1/INDEX.json"] = b'["card.json"]'
    store["models/hqnn-ext/v1/card.json"] = b"{}"
    await publish_pointer(storage, "hqnn-ext", "v1")
    monkeypatch.setattr(catalog, "registry_root", lambda: tmp_path)

    assert [m.id for m in catalog.models()] == ["standard"]
    assert await refresh(storage, tmp_path) == ["hqnn-ext/v1"]
    assert [m.id for m in catalog.models()] == ["standard", "extended"]
    assert await refresh(storage, tmp_path) == []
    with pytest.raises(Invalid):
        catalog.require_model("nope")


async def test_models_are_listed(client, users):
    listed = (await client.get("/models", headers=ALICE)).json()
    assert listed[0]["id"] == "standard" and listed[0]["default"] is True
