"""Training loop: seeded, early-stopped, checkpointed every epoch (Spot reclaims cost minutes at
most — jobs.md) and reporting `{epoch, total_epochs, train_loss, val_loss}` for the live loss
curve in the Quantum Lab."""

from __future__ import annotations

import copy
import logging
import os
import random
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import torch

from app.ml.losses import IS_CLS, MaskedMultiTaskLoss, TargetScaler, label_balanced_weights, pos_weights
from app.ml.model import ModelConfig, MultiTaskNet, build_model
from app.ml.tasks import Head

log = logging.getLogger(__name__)

ProgressFn = Callable[[dict], None]


@dataclass(slots=True)
class TrainConfig:
    epochs: int = 60
    batch_size: int = 64
    lr: float = 1e-3
    quantum_lr: float | None = None  # separate LR for circuit angles; None = same as lr
    weight_decay: float = 1e-5
    patience: int = 10
    grad_clip: float = 1.0
    seed: int = 0
    balance_classes: bool = False
    task_weighting: str = "uniform"  # "uniform" | "inv_sqrt" (see losses.label_balanced_weights)
    lr_schedule: str = "constant"  # "constant" | "plateau": halve the learning rate after 2 epochs without improvement
    head_weights: dict[str, float] = field(default_factory=dict)
    track_grad_variance: bool = False


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)  # noqa: NPY002
    torch.manual_seed(seed)
    os.environ.setdefault("PYTHONHASHSEED", str(seed))


@dataclass(slots=True)
class TrainResult:
    history: list[dict]
    best_epoch: int
    best_val_loss: float
    train_seconds: float
    state_dict: dict
    target_scaler: TargetScaler
    stopped_early: bool
    grad_variance: list[float] = field(default_factory=list)


def _predict_raw(model: MultiTaskNet, x: np.ndarray, batch: int = 512) -> torch.Tensor:
    model.eval()
    outs = []
    with torch.no_grad():
        for i in range(0, len(x), batch):
            outs.append(model(torch.from_numpy(x[i : i + batch])))
    return torch.cat(outs) if outs else torch.empty((0, len(IS_CLS)))


def predict(model: MultiTaskNet, x: np.ndarray, scaler: TargetScaler) -> np.ndarray:
    """Probabilities for classification tasks, original units for regression tasks → [n, 47]."""
    raw = _predict_raw(model, x)
    out = raw.numpy().copy()
    cls = IS_CLS.numpy()
    out[:, cls] = 1.0 / (1.0 + np.exp(-out[:, cls]))
    return scaler.inverse(out)


def _val_loss(model: MultiTaskNet, x: np.ndarray, y_std: np.ndarray, loss_fn: MaskedMultiTaskLoss) -> float:
    if len(x) == 0:
        return float("nan")
    raw = _predict_raw(model, x)
    return float(loss_fn(raw, torch.from_numpy(y_std)))


def save_checkpoint(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    torch.save(payload, tmp)
    tmp.replace(path)  # atomic rename: a reclaim mid-write never corrupts the last checkpoint


def train(
    model_cfg: ModelConfig,
    cfg: TrainConfig,
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_val: np.ndarray,
    y_val: np.ndarray,
    on_progress: ProgressFn | None = None,
    checkpoint_path: Path | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> tuple[MultiTaskNet, TrainResult]:
    """Train one model. If `checkpoint_path` exists, resume from it (same config and seed)."""
    seed_everything(cfg.seed)
    model = build_model(model_cfg)
    scaler = TargetScaler.fit(y_train)
    y_tr, y_va = scaler.transform(y_train), scaler.transform(y_val)
    head_w = {Head(k): v for k, v in cfg.head_weights.items()}
    if cfg.task_weighting not in ("uniform", "inv_sqrt"):
        raise ValueError(f"unknown task_weighting {cfg.task_weighting!r}")
    loss_fn = MaskedMultiTaskLoss(
        head_w,
        pos_weights(y_train) if cfg.balance_classes else None,
        label_balanced_weights(y_train) if cfg.task_weighting == "inv_sqrt" else None,
    )

    core_params = list(model.core.parameters())
    core_ids = {id(p) for p in core_params}
    other = [p for p in model.parameters() if id(p) not in core_ids]
    groups = [{"params": other, "lr": cfg.lr}]
    if core_params:
        groups.append({"params": core_params, "lr": cfg.quantum_lr or cfg.lr, "weight_decay": 0.0})
    opt = torch.optim.AdamW(groups, weight_decay=cfg.weight_decay)
    if cfg.lr_schedule not in ("constant", "plateau"):
        raise ValueError(f"unknown lr_schedule {cfg.lr_schedule!r}")
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, mode="min", factor=0.5, patience=2, min_lr=1e-5) if cfg.lr_schedule == "plateau" else None

    history: list[dict] = []
    best = {"loss": float("inf"), "epoch": -1, "state": copy.deepcopy(model.state_dict())}
    start_epoch, stale = 0, 0
    grad_var: list[float] = []

    if checkpoint_path and checkpoint_path.exists():
        ck = torch.load(checkpoint_path, weights_only=False)
        model.load_state_dict(ck["model"])
        opt.load_state_dict(ck["opt"])
        if sched is not None and ck.get("sched"):
            sched.load_state_dict(ck["sched"])
        history, best, stale = ck["history"], ck["best"], ck["stale"]
        start_epoch = ck["epoch"] + 1
        log.info("resumed from checkpoint at epoch %d", start_epoch)

    gen = torch.Generator().manual_seed(cfg.seed)
    t0 = time.perf_counter()
    stopped_early = False
    n = len(x_train)
    for epoch in range(start_epoch, cfg.epochs):
        if should_cancel and should_cancel():
            break
        model.train()
        gen.manual_seed(cfg.seed * 10_007 + epoch)  # per-epoch order is resume-safe
        perm = torch.randperm(n, generator=gen).numpy()
        total, seen = 0.0, 0
        for i in range(0, n, cfg.batch_size):
            idx = perm[i : i + cfg.batch_size]
            xb = torch.from_numpy(x_train[idx])
            yb = torch.from_numpy(y_tr[idx])
            opt.zero_grad(set_to_none=True)
            loss = loss_fn(model(xb), yb)
            if not torch.isfinite(loss):
                raise FloatingPointError("non-finite training loss; lower the learning rate")
            loss.backward()
            if cfg.track_grad_variance and hasattr(model.core, "weights") and model.core.weights.grad is not None:
                grad_var.append(float(model.core.weights.grad.var()))
            torch.nn.utils.clip_grad_norm_(model.parameters(), cfg.grad_clip)
            opt.step()
            total += loss.item() * len(idx)
            seen += len(idx)
        train_loss = total / max(seen, 1)
        val_loss = _val_loss(model, x_val, y_va, loss_fn)
        if sched is not None and np.isfinite(val_loss):
            sched.step(val_loss)
        rec = {"epoch": epoch + 1, "total_epochs": cfg.epochs, "train_loss": train_loss, "val_loss": val_loss}
        if sched is not None:
            rec["lr"] = opt.param_groups[0]["lr"]
        history.append(rec)
        if on_progress:
            on_progress(rec)

        improved = val_loss < best["loss"] - 1e-6
        if improved or np.isnan(val_loss):
            best = {"loss": val_loss, "epoch": epoch + 1, "state": copy.deepcopy(model.state_dict())}
            stale = 0
        else:
            stale += 1
        if checkpoint_path:
            save_checkpoint(
                checkpoint_path,
                {"model": model.state_dict(), "opt": opt.state_dict(), "history": history, "sched": sched.state_dict() if sched else None,
                 "best": best, "stale": stale, "epoch": epoch, "cfg": asdict(cfg)},
            )  # fmt: skip
        if stale >= cfg.patience:
            stopped_early = True
            break

    if best["epoch"] >= 0:
        model.load_state_dict(best["state"])
    result = TrainResult(
        history=history, best_epoch=best["epoch"], best_val_loss=best["loss"],
        train_seconds=time.perf_counter() - t0, state_dict=copy.deepcopy(model.state_dict()),
        target_scaler=scaler, stopped_early=stopped_early, grad_variance=grad_var,
    )  # fmt: skip
    return model, result
