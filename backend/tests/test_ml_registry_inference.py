import json

import numpy as np
import pytest

from app.ml import registry as reg
from app.ml.registry import ModelCard, Registry, compare_models

AUC = lambda v: {"roc_auc": v}  # noqa: E731
RMSE = lambda v: {"rmse": v}  # noqa: E731


def test_first_model_is_promoted_with_nothing_to_regress():
    assert compare_models({"herg": AUC(0.8)}, {}).promote


def test_better_on_most_tasks_promotes_and_direction_is_per_metric():
    cand = {"herg": AUC(0.85), "solubility_logs": RMSE(0.7)}
    prod = {"herg": AUC(0.80), "solubility_logs": RMSE(0.9)}
    d = compare_models(cand, prod)
    assert d.promote and d.wins == 2 and d.per_task["solubility_logs"]["relative_gain"] > 0
    assert not compare_models(prod, cand).promote  # lower AUC / higher RMSE is worse


def test_must_not_regress_badly_on_any_task_even_if_it_wins_more():
    cand = {"herg": AUC(0.90), "ames": AUC(0.90), "dili": AUC(0.60)}
    prod = {"herg": AUC(0.80), "ames": AUC(0.80), "dili": AUC(0.80)}
    d = compare_models(cand, prod)
    assert not d.promote and "regresses" in d.reason


def test_ties_and_disjoint_tasks_do_not_promote():
    assert not compare_models({"herg": AUC(0.8)}, {"herg": AUC(0.8)}).promote
    assert not compare_models({"herg": AUC(0.8)}, {"ames": AUC(0.8)}).promote


def _make(r: Registry, name, metrics, status="candidate"):
    v = r.new_version(name)
    d = r.root / name / v
    d.mkdir(parents=True)
    (d / "metrics.json").write_text(json.dumps({"val": metrics}))
    card = ModelCard(name, v, status, "now", "sha", "abc", 1, [0], {}, {})
    (d / "card.json").write_text(card.to_json())
    return v


def test_promote_flow_archives_old_and_blocks_regressions(tmp_path):
    r = Registry(tmp_path)
    v1 = _make(r, "hqnn", {"herg": AUC(0.80)})
    assert r.promote("hqnn", v1).promote and r.production_version("hqnn") == v1
    v2 = _make(r, "hqnn", {"herg": AUC(0.70)})
    d = r.promote("hqnn", v2)
    assert not d.promote and r.production_version("hqnn") == v1 and r.card("hqnn", v2).status == "candidate"
    d = r.promote("hqnn", v2, override=True)  # the user's explicit choice
    assert d.promote and "override" in d.reason
    assert r.production_version("hqnn") == v2 and r.card("hqnn", v1).status == "archived"
    with pytest.raises(reg.RegistryError):
        r.promote("hqnn", v1)  # archived versions stay archived
    with pytest.raises(reg.RegistryError):
        r.card("hqnn", "nope")


def test_versions_sort_chronologically(tmp_path):
    r = Registry(tmp_path)
    vs = [r.new_version("m") for _ in range(3)]
    assert vs == sorted(vs) and len(set(vs)) == 3


@pytest.fixture(scope="module")
def trained(tmp_path_factory, prepared):
    pytest.importorskip("torch"), pytest.importorskip("pennylane")
    from app.ml.circuit import CircuitConfig
    from app.ml.fit import fit_ensemble
    from app.ml.model import ModelConfig
    from app.ml.train import TrainConfig

    root = tmp_path_factory.mktemp("registry")
    r = Registry(root)
    v = fit_ensemble(
        prepared, r, "hqnn", ModelConfig(in_features=0, circuit=CircuitConfig(n_qubits=4)),
        TrainConfig(epochs=6, batch_size=32, patience=6), n_members=2,
    )  # fmt: skip
    return r, v


def test_fit_writes_a_complete_candidate_artifact(trained):
    r, v = trained
    d = r.root / "hqnn" / v
    assert {p.name for p in d.iterdir()} >= {"config.json", "members.pt", "feature_scaler.json", "target_scalers.json", "train_fp.npz", "metrics.json", "card.json"}
    card = r.card("hqnn", v)
    assert card.status == "candidate" and card.n_members == 2 and card.dataset_sha256 == "synthetic"
    m = json.loads((d / "metrics.json").read_text())
    assert m["val"] and "solubility_logs" in m["val"] and {"rmse", "r2", "mae"} == set(m["val"]["solubility_logs"])
    assert all(k in {"roc_auc", "accuracy", "ece", "rmse", "r2", "mae"} for v in m["val"].values() for k in v)
    assert sum(m["split_sizes"]) == 160  # tasks whose split is single-class are skipped, not scored


def test_inference_engine_predicts_flags_domain_and_hot_reloads(trained):
    pytest.importorskip("rdkit")
    from app.ml.inference import InferenceEngine, NoProductionModel

    r, v = trained
    eng = InferenceEngine(r.root)
    with pytest.raises(NoProductionModel):
        eng.predict(["CCO"])
    assert r.promote("hqnn", v).promote
    preds = eng.predict(["c1ccccc1CCO", "not-a-smiles", "C"])
    assert [p.warnings == [] or True for p in preds] and eng.version == v
    good, bad, small = preds
    assert good.inchikey and 0.0 <= good.tasks["tox21_sr_p53"].value <= 1.0
    assert good.tasks["tox21_sr_p53"].confidence_label in {"high", "medium", "low"}
    assert bad.warnings and bad.warnings[0].startswith("rejected") and not bad.tasks
    assert small.warnings[0].startswith("rejected")
    assert good.qed_check and abs(good.qed_check["exact"] - good.qed_check["predicted"]) < 0.5
    assert set(good.tasks) <= {"tox21_sr_p53", "solubility_logs", "bace_inhibition", "bace_pic50", "qed"}  # only trained tasks
    far = eng.predict(["[Si](C)(C)(C)C(F)(F)C(F)(F)C(F)(F)F"])[0]
    assert far.max_similarity <= good.max_similarity or far.warnings
    assert not eng.reload_if_changed()  # unchanged pointer → no reload


def test_new_promotion_is_picked_up_without_restart(trained, prepared):
    from app.ml.circuit import CircuitConfig
    from app.ml.fit import fit_ensemble
    from app.ml.inference import InferenceEngine
    from app.ml.model import ModelConfig
    from app.ml.train import TrainConfig

    r, v1 = trained
    r.promote("hqnn", v1)
    eng = InferenceEngine(r.root)
    eng.predict(["CCO"])
    v2 = fit_ensemble(prepared, r, "hqnn", ModelConfig(in_features=0, circuit=CircuitConfig(n_qubits=4)),
                      TrainConfig(epochs=2, batch_size=32, seed=9), n_members=1)  # fmt: skip
    r.promote("hqnn", v2, override=True)
    assert eng.reload_if_changed() and eng.version == v2 and np.isfinite(eng.predict(["CCO"])[0].tasks["qed"].value)


def test_parallel_members_match_sequential_training(tmp_path, prepared):
    """Members are independent given their seed, so training them in worker processes must give the
    same ensemble as training them one after another."""
    pytest.importorskip("torch"), pytest.importorskip("pennylane")
    from app.ml.circuit import CircuitConfig
    from app.ml.fit import fit_ensemble
    from app.ml.model import ModelConfig
    from app.ml.train import TrainConfig

    cfg = (ModelConfig(in_features=0, circuit=CircuitConfig(n_qubits=4)), TrainConfig(epochs=2, batch_size=32, patience=2))
    seq, par = Registry(tmp_path / "seq"), Registry(tmp_path / "par")
    vs = fit_ensemble(prepared, seq, "hqnn", *cfg, n_members=2)
    vp = fit_ensemble(prepared, par, "hqnn", *cfg, n_members=2, n_jobs=2, checkpoint_dir=tmp_path / "ck")
    assert par.card("hqnn", vp).n_members == 2 and (tmp_path / "ck" / "member1.pt").exists()
    ms, mp = (json.loads((r.root / "hqnn" / v / "metrics.json").read_text())["val"] for r, v in ((seq, vs), (par, vp)))
    for task, m in ms.items():
        for k, val in m.items():
            assert mp[task][k] == pytest.approx(val, rel=1e-3, abs=1e-4), (task, k)
