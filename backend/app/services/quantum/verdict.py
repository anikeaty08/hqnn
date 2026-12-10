"""A training run in one plain sentence: which model did better, by how much, and whether that gap means
anything with the number of seeds used. Pure, so the wording is testable."""

from __future__ import annotations

METRIC_NAMES = {"roc_auc": "ROC-AUC", "pr_auc": "PR-AUC", "rmse": "error (RMSE)", "mae": "error (MAE)", "r2": "R²", "accuracy": "accuracy"}
CLOSE = 0.01  # relative gap below which the two are called level


def run_verdict(metrics: dict | None) -> dict | None:
    if not metrics:
        return None
    q, c = (metrics.get("quantum") or {}).get("primary"), (metrics.get("classical") or {}).get("primary")
    if q is None or c is None:
        return None
    key = metrics.get("primary_metric", "score")
    name = METRIC_NAMES.get(key, key)
    higher = bool(metrics.get("higher_is_better", True))
    direction = "higher is better" if higher else "lower is better"
    gap = abs(q - c) / max(abs(c), 1e-9)
    members = (metrics.get("quantum") or {}).get("n_members") or 1
    if gap < CLOSE:
        winner, headline = "level", "Quantum and classical are level"
    else:
        winner = "quantum" if (q > c) == higher else "classical"
        headline = f"The {winner} model did better"
    caution = (None if winner == "level" or members >= 3 else
               "One run each: a different random seed could reverse this. Use a sweep with 3 or more seeds before relying on it.")  # fmt: skip
    return {"winner": winner, "headline": headline, "caution": caution,
            "detail": f"{name}: quantum {q:.3f}, classical {c:.3f} ({direction})"}
