"""Deep ensemble: the spread across members is the confidence the report shows
(hqnn.md "Uncertainty"), combined with an applicability-domain check against the training set."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.ml.features import max_tanimoto
from app.ml.losses import IS_CLS, TargetScaler
from app.ml.model import MultiTaskNet
from app.ml.tasks import TASKS
from app.ml.train import predict

AD_THRESHOLD = 0.3  # max Tanimoto to training set below which a molecule is "far from the data"


@dataclass(slots=True)
class EnsemblePrediction:
    mean: np.ndarray  # [n, 47]
    std: np.ndarray  # [n, 47] spread across members (probability units / label units)
    max_similarity: np.ndarray  # [n] applicability domain
    confidence: np.ndarray  # [n, 47] in [0, 1]
    in_domain: np.ndarray  # [n] bool

    def confidence_label(self, i: int, j: int) -> str:
        c = float(self.confidence[i, j])
        if not self.in_domain[i]:
            return "low"
        return "high" if c >= 0.75 else "medium" if c >= 0.45 else "low"


def predict_ensemble(
    members: list[MultiTaskNet],
    scalers: list[TargetScaler],
    x: np.ndarray,
    query_fp: np.ndarray,
    train_fp: np.ndarray,
    y_label_std: np.ndarray | None = None,
) -> EnsemblePrediction:
    """Mean/std over members. Confidence: 1 - spread relative to the task's natural scale
    (0.5 for probabilities, the label std for regression), then capped for out-of-domain
    molecules."""
    preds = np.stack([predict(m, x, s) for m, s in zip(members, scalers, strict=True)])
    mean, std = preds.mean(axis=0), preds.std(axis=0)
    scale = np.where(IS_CLS.numpy(), 0.5, 1.0).astype(np.float32)
    if y_label_std is not None:
        scale = np.where(IS_CLS.numpy(), 0.5, np.maximum(y_label_std, 1e-6)).astype(np.float32)
    conf = np.clip(1.0 - std / scale, 0.0, 1.0)
    sim = max_tanimoto(query_fp, train_fp) if len(train_fp) else np.zeros(len(x), dtype=np.float32)
    in_domain = sim >= AD_THRESHOLD
    conf = np.where(in_domain[:, None], conf, np.minimum(conf, 0.3))
    return EnsemblePrediction(mean, std, sim, conf, in_domain)


def task_index(key: str) -> int:
    for i, t in enumerate(TASKS):
        if t.key == key:
            return i
    raise KeyError(key)
