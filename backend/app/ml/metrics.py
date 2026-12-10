"""Evaluation metrics in plain numpy, so they are exact, dependency-light and unit-testable.

All functions take 1-D arrays and ignore NaN labels (masked tasks)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def _clean(y_true, y_score):
    y_true = np.asarray(y_true, dtype=float)
    y_score = np.asarray(y_score, dtype=float)
    keep = ~(np.isnan(y_true) | np.isnan(y_score))
    return y_true[keep], y_score[keep]


def roc_auc(y_true, y_score) -> float:
    """Rank-based (Mann-Whitney) AUC with average ranks for ties. NaN if one class is missing."""
    y, s = _clean(y_true, y_score)
    pos = y == 1
    n_pos, n_neg = int(pos.sum()), int((~pos).sum())
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    order = np.argsort(s, kind="mergesort")
    s_sorted = s[order]
    ranks = np.empty(len(s), dtype=float)
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and s_sorted[j + 1] == s_sorted[i]:
            j += 1
        ranks[order[i : j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return float((ranks[pos].sum() - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg))


def roc_curve(y_true, y_score, max_points: int = 200) -> dict[str, list[float]]:
    y, s = _clean(y_true, y_score)
    if len(y) == 0 or y.sum() in (0, len(y)):
        return {"fpr": [], "tpr": []}
    order = np.argsort(-s, kind="mergesort")
    y = y[order]
    tps = np.cumsum(y == 1)
    fps = np.cumsum(y == 0)
    tpr = np.concatenate([[0.0], tps / tps[-1]])
    fpr = np.concatenate([[0.0], fps / fps[-1]])
    if len(fpr) > max_points:
        idx = np.linspace(0, len(fpr) - 1, max_points).astype(int)
        fpr, tpr = fpr[idx], tpr[idx]
    return {"fpr": fpr.tolist(), "tpr": tpr.tolist()}


def rmse(y_true, y_pred) -> float:
    y, p = _clean(y_true, y_pred)
    return float("nan") if len(y) == 0 else float(np.sqrt(np.mean((y - p) ** 2)))


def mae(y_true, y_pred) -> float:
    y, p = _clean(y_true, y_pred)
    return float("nan") if len(y) == 0 else float(np.mean(np.abs(y - p)))


def r2(y_true, y_pred) -> float:
    y, p = _clean(y_true, y_pred)
    if len(y) < 2:
        return float("nan")
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    if ss_tot == 0.0:
        return float("nan")
    return float(1.0 - np.sum((y - p) ** 2) / ss_tot)


def accuracy(y_true, y_prob, threshold: float = 0.5) -> float:
    y, p = _clean(y_true, y_prob)
    return float("nan") if len(y) == 0 else float(np.mean((p >= threshold) == (y == 1)))


def confusion_matrix(y_true, y_prob, threshold: float = 0.5) -> dict[str, int]:
    y, p = _clean(y_true, y_prob)
    pred = p >= threshold
    return {
        "tp": int(np.sum(pred & (y == 1))),
        "fp": int(np.sum(pred & (y == 0))),
        "tn": int(np.sum(~pred & (y == 0))),
        "fn": int(np.sum(~pred & (y == 1))),
    }


def expected_calibration_error(y_true, y_prob, bins: int = 10) -> float:
    """Equal-width-bin ECE for binary probabilities."""
    y, p = _clean(y_true, y_prob)
    if len(y) == 0:
        return float("nan")
    edges = np.linspace(0.0, 1.0, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    ece = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            ece += m.mean() * abs(float(y[m].mean()) - float(p[m].mean()))
    return float(ece)


@dataclass(frozen=True, slots=True)
class MeanStd:
    mean: float
    std: float
    n: int

    def __str__(self) -> str:
        return f"{self.mean:.3f} ± {self.std:.3f}"


def mean_std(values) -> MeanStd:
    v = np.asarray([x for x in values if x is not None and not np.isnan(x)], dtype=float)
    if len(v) == 0:
        return MeanStd(float("nan"), float("nan"), 0)
    return MeanStd(float(v.mean()), float(v.std(ddof=1)) if len(v) > 1 else 0.0, len(v))


def evaluate_task(kind: str, y_true, y_pred) -> dict[str, float]:
    """Metric bundle for one task: classification gets AUC/ECE/accuracy, regression RMSE/R²/MAE."""
    if kind == "classification":
        return {
            "roc_auc": roc_auc(y_true, y_pred),
            "accuracy": accuracy(y_true, y_pred),
            "ece": expected_calibration_error(y_true, y_pred),
        }
    return {"rmse": rmse(y_true, y_pred), "r2": r2(y_true, y_pred), "mae": mae(y_true, y_pred)}


# Higher-is-better for these; lower-is-better for the rest.
HIGHER_IS_BETTER = {"roc_auc", "accuracy", "r2"}
PRIMARY_METRIC = {"classification": "roc_auc", "regression": "rmse"}
