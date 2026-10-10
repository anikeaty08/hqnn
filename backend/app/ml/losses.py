"""Masked multi-task loss: BCE for probabilities, MSE for numbers, NaN labels contribute nothing,
per-head weights (hqnn.md)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import torch
from torch.nn import functional as F  # noqa: N812

from app.ml.tasks import TASKS, Head, Kind

IS_CLS = torch.tensor([t.kind is Kind.CLASSIFICATION for t in TASKS])
HEAD_OF = [t.head for t in TASKS]


@dataclass(slots=True)
class TargetScaler:
    """Per-task mean/std of regression labels, fit on the training split."""

    mean: np.ndarray
    std: np.ndarray

    @classmethod
    def fit(cls, y: np.ndarray) -> TargetScaler:
        mean = np.zeros(y.shape[1], dtype=np.float32)
        std = np.ones(y.shape[1], dtype=np.float32)
        for j, t in enumerate(TASKS):
            if t.kind is Kind.REGRESSION:
                col = y[:, j][~np.isnan(y[:, j])]
                if len(col) > 1:
                    mean[j] = col.mean()
                    std[j] = max(float(col.std()), 1e-6)
        return cls(mean, std)

    def transform(self, y: np.ndarray) -> np.ndarray:
        out = y.copy()
        reg = ~IS_CLS.numpy()
        out[:, reg] = (y[:, reg] - self.mean[reg]) / self.std[reg]
        return out

    def inverse(self, pred: np.ndarray) -> np.ndarray:
        out = pred.copy()
        reg = ~IS_CLS.numpy()
        out[:, reg] = pred[:, reg] * self.std[reg] + self.mean[reg]
        return out

    def to_dict(self) -> dict:
        return {"mean": self.mean.tolist(), "std": self.std.tolist()}

    @classmethod
    def from_dict(cls, d: dict) -> TargetScaler:
        return cls(np.asarray(d["mean"], dtype=np.float32), np.asarray(d["std"], dtype=np.float32))


class MaskedMultiTaskLoss:
    def __init__(
        self,
        head_weights: dict[Head, float] | None = None,
        pos_weight: np.ndarray | None = None,
        task_weights: np.ndarray | None = None,
    ):
        w = np.array([(head_weights or {}).get(h, 1.0) * t.weight for h, t in zip(HEAD_OF, TASKS, strict=True)])
        if task_weights is not None:
            w = w * task_weights
        self.task_weight = torch.tensor(w, dtype=torch.float32)
        self.pos_weight = None if pos_weight is None else torch.tensor(pos_weight, dtype=torch.float32)

    def __call__(self, out: torch.Tensor, y: torch.Tensor) -> torch.Tensor:
        """`y` holds raw 0/1 labels for classification and *standardised* values for regression;
        NaN marks "no label". Returns the weighted mean over labelled entries."""
        mask = ~torch.isnan(y)
        y0 = torch.where(mask, y, torch.zeros_like(y))
        cls = IS_CLS.to(out.device)
        bce = F.binary_cross_entropy_with_logits(
            out, y0, reduction="none",
            pos_weight=None if self.pos_weight is None else self.pos_weight.to(out.device),
        )
        mse = (out - y0) ** 2
        per = torch.where(cls, bce, mse)
        w = self.task_weight.to(out.device) * mask
        denom = w.sum().clamp_min(1e-8)
        return (per * w).sum() / denom


def label_balanced_weights(y_train: np.ndarray) -> np.ndarray:
    """1/sqrt(label count) per task, mean 1 over labelled tasks. With uniform weights the loss is a
    mean over labels, so a task with 86k labels (computed QED) outweighs one with 465 (DILI) ~185x;
    the square root narrows that to ~14x without letting a few hundred labels dominate."""
    n = (~np.isnan(y_train)).sum(axis=0).astype(np.float32)
    w = np.where(n > 0, 1.0 / np.sqrt(np.maximum(n, 1.0)), 0.0).astype(np.float32)
    labelled = n > 0
    return w / w[labelled].mean() if labelled.any() else w


def pos_weights(y_train: np.ndarray, clip: float = 10.0) -> np.ndarray:
    """neg/pos ratio for each classification task, clipped; 1 for regression tasks."""
    pw = np.ones(y_train.shape[1], dtype=np.float32)
    for j, t in enumerate(TASKS):
        if t.kind is Kind.CLASSIFICATION:
            col = y_train[:, j][~np.isnan(y_train[:, j])]
            pos = float((col == 1).sum())
            neg = float((col == 0).sum())
            if pos > 0 and neg > 0:
                pw[j] = min(clip, neg / pos)
    return pw
