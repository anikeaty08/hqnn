"""One shape for a prediction on screen, used both for a fresh run and for reopening a stored one."""

from __future__ import annotations

from app.ml.serving.meaning import read_yes_no
from app.ml.serving.size_domain import label_for_confidence
from app.ml.tasks import TASK_BY_KEY


def prediction_entry(key: str, value: float, confidence: float | None, confidence_label: str | None = None, kind: str | None = None) -> dict:
    task = TASK_BY_KEY.get(key)
    kind = kind or (task.kind.value if task else "regression")
    reading, tone = read_yes_no(key, value) if kind == "classification" else (None, None)
    return {"name": task.name if task else key, "value": value, "kind": kind, "confidence": confidence,
            "confidence_label": confidence_label or label_for_confidence(confidence or 0.0), "unit": task.unit if task else "",
            "source": "model", "label": reading, "reading": reading, "tone": tone}  # fmt: skip
