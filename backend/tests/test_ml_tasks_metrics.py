import numpy as np
import pytest

from app.ml import metrics
from app.ml.datasets import REGISTRY
from app.ml.tasks import BENCHMARK_TASKS, HEAD_ORDER, TASK_BY_KEY, TASK_KEYS, TASKS, Kind, head_sizes


def test_forty_seven_endpoints_in_six_heads():
    assert len(TASKS) == 47 and len(set(TASK_KEYS)) == 47
    assert head_sizes()[HEAD_ORDER[0]] == 19  # toxicity
    assert dict((h.value, n) for h, n in head_sizes().items()) == {
        "toxicity": 19, "adme": 19, "physchem": 3, "bioactivity": 2, "binding": 3, "drug_likeness": 1,
    }  # fmt: skip


def test_tasks_are_grouped_in_head_order():
    heads = [t.head for t in TASKS]
    assert heads == sorted(heads, key=HEAD_ORDER.index)


def test_benchmark_tasks_exist_and_match_the_design():
    assert set(BENCHMARK_TASKS) == {"toxicity", "solubility", "bioactivity", "drug_likeness", "binding_affinity"}
    assert TASK_BY_KEY[BENCHMARK_TASKS["toxicity"]].kind is Kind.CLASSIFICATION
    assert TASK_BY_KEY[BENCHMARK_TASKS["binding_affinity"]].kind is Kind.REGRESSION


def test_every_task_is_labelled_by_some_dataset():
    assert {t for s in REGISTRY.values() for t in s.labels.values()} == set(TASK_KEYS)


def test_auc_perfect_inverse_and_ties():
    assert metrics.roc_auc([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]) == 1.0
    assert metrics.roc_auc([0, 0, 1, 1], [0.9, 0.8, 0.2, 0.1]) == 0.0
    assert metrics.roc_auc([0, 1, 0, 1], [0.5, 0.5, 0.5, 0.5]) == 0.5
    assert np.isnan(metrics.roc_auc([1, 1, 1], [0.1, 0.2, 0.3]))


def test_auc_matches_sklearn():
    sk = pytest.importorskip("sklearn.metrics")
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 500)
    s = np.round(rng.random(500), 1)  # many ties
    assert metrics.roc_auc(y, s) == pytest.approx(sk.roc_auc_score(y, s))


def test_nan_labels_are_ignored():
    assert metrics.roc_auc([0, np.nan, 1, 1, 0], [0.1, 0.9, 0.9, 0.8, 0.2]) == 1.0
    assert metrics.rmse([1.0, np.nan], [2.0, 5.0]) == 1.0


def test_regression_metrics():
    y, p = [1.0, 2.0, 3.0], [1.0, 2.0, 4.0]
    assert metrics.rmse(y, p) == pytest.approx(np.sqrt(1 / 3))
    assert metrics.mae(y, p) == pytest.approx(1 / 3)
    assert metrics.r2(y, y) == 1.0
    assert np.isnan(metrics.r2([2, 2, 2], [1, 2, 3]))


def test_ece_perfectly_calibrated_is_small_and_overconfident_is_large():
    rng = np.random.default_rng(0)
    p = rng.random(20000)
    y = (rng.random(20000) < p).astype(float)
    assert metrics.expected_calibration_error(y, p) < 0.02
    assert metrics.expected_calibration_error(y, np.where(p > 0.5, 1.0, 0.0)) > 0.2


def test_confusion_and_mean_std():
    assert metrics.confusion_matrix([1, 0, 1, 0], [0.9, 0.9, 0.1, 0.1]) == {"tp": 1, "fp": 1, "tn": 1, "fn": 1}
    ms = metrics.mean_std([1.0, 2.0, 3.0, np.nan])
    assert (ms.mean, ms.std, ms.n) == (2.0, 1.0, 3)
