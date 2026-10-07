import numpy as np
import pandas as pd
import pytest

pytest.importorskip("torch"), pytest.importorskip("pennylane"), pytest.importorskip("xgboost")
from app.ml import experiments  # noqa: E402
from app.ml.benchmark import (  # noqa: E402
    BenchmarkConfig, run_benchmark, run_single, save_outputs, summarise, results_markdown, verdicts,
)
from app.ml.circuit import CircuitConfig  # noqa: E402
from app.ml.train import TrainConfig  # noqa: E402

pytestmark = pytest.mark.timeout(1500)  # the full grid trains 16 models; slow when the CPU is shared
FAST = TrainConfig(epochs=3, batch_size=32, patience=3)
CIRC = CircuitConfig(n_qubits=4, n_layers=1)


def _cfg(**kw):
    return BenchmarkConfig(models=("hqnn", "classical_twin", "rf", "xgboost"), tasks={"toxicity": "tox21_sr_p53", "solubility": "solubility_logs"},
                           seeds=(0, 1), circuit=CIRC, train=FAST, **kw)  # fmt: skip


def test_config_guards():
    with pytest.raises(ValueError):
        BenchmarkConfig(models=("magic",))
    with pytest.raises(ValueError):
        BenchmarkConfig(seeds=(0,))  # a single seed has no std
    with pytest.raises(ValueError):
        BenchmarkConfig(tasks={"x": "not_a_task"})


@pytest.fixture(scope="module")
def results(prepared):
    return run_benchmark(prepared, _cfg())


def test_one_result_per_property_model_seed_with_cost_columns(results):
    assert len(results) == 2 * 4 * 2
    assert {(r.property, r.model, r.seed) for r in results} == {(p, m, s) for p in ("toxicity", "solubility") for m in ("hqnn", "classical_twin", "rf", "xgboost") for s in (0, 1)}  # fmt: skip
    r = results[0]
    assert r.n_params > 0 and r.train_seconds > 0 and r.infer_ms_per_1k >= 0 and r.n_train > r.n_val
    assert {"roc_auc", "ece", "accuracy"} <= set(r.test) or {"rmse", "r2", "mae"} <= set(r.test)


def test_seeds_change_the_split_and_models_share_it(results):
    by = {(r.property, r.model, r.seed): r for r in results}
    for m in ("hqnn", "rf"):  # same split size for every model of a seed; fairness
        assert by["toxicity", m, 0].n_test == by["toxicity", "xgboost", 0].n_test
    assert by["toxicity", "rf", 0].test != by["toxicity", "rf", 1].test


def test_hqnn_and_twin_have_matching_parameter_budgets(results):
    p = {r.model: r.n_params for r in results if r.property == "toxicity"}
    assert abs(p["hqnn"] - p["classical_twin"]) < 50


def test_summary_markdown_and_verdicts_are_honest_and_complete(results, tmp_path):
    s = summarise(results)
    assert set(s["model"]) == {"hqnn", "classical_twin", "rf", "xgboost"} and (s["seeds"] == 2).all()
    assert "±" in s.loc[0, s.loc[0, "primary"]]
    md = results_markdown(s)
    assert md.count("\n") == len(s) + 1 and "ROC_AUC" in md and "RMSE" in md
    v = verdicts(s)
    assert len(v) == 2 * 3 and all(any(w in x for w in ("beats", "trails", "within noise of")) for x in v)
    save_outputs(results, tmp_path)
    assert {p.name for p in tmp_path.iterdir()} == {"runs.csv", "summary.csv", "results.md"}
    assert len(pd.read_csv(tmp_path / "runs.csv")) == len(results)


def test_small_data_fraction_reduces_training_rows_only(prepared):
    cfg = _cfg()
    full = run_single(prepared, "toxicity", "tox21_sr_p53", "rf", 0, cfg)
    small = run_single(prepared, "toxicity", "tox21_sr_p53", "rf", 0, cfg, train_fraction=0.25)
    assert small.n_train < full.n_train * 0.3 and small.n_test == full.n_test and small.n_val == full.n_val


def test_too_few_labels_fails_loudly(prepared):
    with pytest.raises(ValueError, match="too few labels"):
        run_benchmark(prepared, BenchmarkConfig(models=("rf",), tasks={"x": "herg"}, seeds=(0, 1)))


def test_sweep_spec_and_points():
    with pytest.raises(ValueError):
        experiments.SweepSpec("learning_rate", (1,))
    with pytest.raises(ValueError):
        experiments.SweepSpec("qubits", ())
    cfg = _cfg()
    c, f = experiments.apply_point(cfg, "noise_p", 0.05)
    assert c.backend == "noisy_simulator" and c.noise_p == 0.05 and f is None
    assert experiments.apply_point(cfg, "noise_p", 0.0)[0].backend == "simulator"
    assert experiments.apply_point(cfg, "qubits", 6)[0].n_qubits == 6
    assert experiments.apply_point(cfg, "train_fraction", 0.1)[1] == 0.1
    assert experiments.apply_point(cfg, "feature_map", "zz")[0].feature_map == "zz"


def test_sweep_produces_one_run_per_point_model_seed_and_can_cancel(prepared):
    cfg = _cfg()
    spec = experiments.SweepSpec("feature_map", ("angle", "zz"), seeds=(0, 1), models=("hqnn",))
    res = experiments.run_sweep(prepared, "toxicity", "tox21_sr_p53", spec, cfg)
    assert len(res) == 4 and {r.variant["feature_map"] for r in res} == {"angle", "zz"}
    n = {"c": 0}
    res = experiments.run_sweep(prepared, "toxicity", "tox21_sr_p53", spec, cfg, should_cancel=lambda: n.__setitem__("c", n["c"] + 1) or n["c"] > 2)  # noqa: E501
    assert len(res) == 2


def test_gradient_variance_shrinks_with_more_qubits():
    small = experiments.gradient_variance(2, (2,), n_inits=30)[0]["grad_variance"]
    big = experiments.gradient_variance(8, (2,), n_inits=30)[0]["grad_variance"]
    assert big < small and np.isfinite(big) and big > 0
