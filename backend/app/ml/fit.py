"""Train a deep ensemble on the pooled multi-task data and write it to the registry as a
`candidate`. Also: artifact loading, shared by the inference engine."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

import numpy as np
import torch

from app.ml import features, metrics
from app.ml.ensemble import AD_THRESHOLD  # noqa: F401  (re-exported for callers)
from app.ml.losses import TargetScaler
from app.ml.model import ModelConfig, MultiTaskNet, build_model
from app.ml.pipeline import Prepared, global_split
from app.ml.registry import ModelCard, Registry, _atomic_write
from app.ml.splits import Split
from app.ml.tasks import TASKS, Kind
from app.ml.train import TrainConfig, predict, train

MIN_EVAL_LABELS = 10


def git_commit() -> str:
    image_revision = os.getenv("HQNN_CODE_COMMIT")
    if image_revision:
        return image_revision
    git = shutil.which("git")
    if git is None:
        return "unknown"
    try:
        out = subprocess.run(  # noqa: S603 - executable is resolved to an absolute path
            [git, "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        return out.stdout.strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def design_matrix(
    prepared: Prepared, scaler: features.FeatureScaler, rows: np.ndarray
) -> np.ndarray:
    return features.combine(scaler.transform(prepared.desc[rows]), prepared.fp[rows])


def evaluate_matrix(y: np.ndarray, pred: np.ndarray) -> dict[str, dict[str, float]]:
    """Per-task metrics for every task with enough labels (and both classes, if binary)."""
    out: dict[str, dict[str, float]] = {}
    for j, t in enumerate(TASKS):
        col = y[:, j]
        valid = ~np.isnan(col)
        if valid.sum() < MIN_EVAL_LABELS:
            continue
        if t.kind is Kind.CLASSIFICATION and len(np.unique(col[valid])) < 2:
            continue
        out[t.key] = metrics.evaluate_task(t.kind.value, col, pred[:, j])
    return out


def fit_ensemble(
    prepared: Prepared,
    registry: Registry,
    name: str,
    base_cfg: ModelConfig,
    train_cfg: TrainConfig,
    n_members: int = 5,
    split: Split | None = None,
    split_seed: int = 0,
    on_progress: Callable[[dict], None] | None = None,
    checkpoint_dir: Path | None = None,
    notes: str = "",
    train_fraction: float = 1.0,
    should_cancel: Callable[[], bool] | None = None,
    n_jobs: int = 1,
) -> str:
    """Returns the new (candidate) version string. Members differ only in seed. `n_jobs > 1` trains
    members in parallel processes (offline CLI runs; cancellation is only polled when sequential)."""
    split = split or global_split(prepared, split_seed)
    if train_fraction < 1.0:  # small-data regime: val/test are untouched
        from app.ml.splits import Split, subsample_train

        split = Split(
            subsample_train(split.train, train_fraction, split_seed), split.val, split.test
        )
    y = prepared.labels
    scaler = features.FeatureScaler.fit(prepared.desc[split.train])
    x_tr, x_va, x_te = (
        design_matrix(prepared, scaler, r) for r in (split.train, split.val, split.test)
    )
    y_tr, y_va, y_te = y[split.train], y[split.val], y[split.test]

    members: list[MultiTaskNet] = []
    t_scalers: list[TargetScaler] = []
    seeds = [train_cfg.seed + i for i in range(n_members)]
    member_cfg = ModelConfig.from_dict({**base_cfg.to_dict(), "in_features": x_tr.shape[1]})
    if n_jobs > 1 and n_members > 1 and should_cancel is None:
        members, t_scalers = _fit_members_parallel(
            member_cfg, train_cfg, seeds, (x_tr, y_tr, x_va, y_va), checkpoint_dir, n_jobs
        )
        seeds_to_train: list[int] = []
    else:
        seeds_to_train = seeds
    for i, seed in enumerate(seeds_to_train):
        cfg = TrainConfig(**{**asdict(train_cfg), "seed": seed})
        ck = checkpoint_dir / f"member{i}.pt" if checkpoint_dir else None

        def prog(rec: dict, i: int = i) -> None:
            if on_progress:
                on_progress({**rec, "member": i + 1, "members": n_members})

        model, res = train(
            ModelConfig.from_dict({**base_cfg.to_dict(), "in_features": x_tr.shape[1]}),
            cfg,
            x_tr,
            y_tr,
            x_va,
            y_va,
            on_progress=prog,
            checkpoint_path=ck,
            should_cancel=should_cancel,
        )
        if should_cancel and should_cancel():
            raise InterruptedError("training cancelled")
        members.append(model)
        t_scalers.append(res.target_scaler)

    def ens(x: np.ndarray) -> np.ndarray:
        return np.mean([predict(m, x, s) for m, s in zip(members, t_scalers, strict=True)], axis=0)

    version = registry.new_version(name)
    d = registry.root / name / version
    d.mkdir(parents=True, exist_ok=True)
    model_cfg = ModelConfig.from_dict({**base_cfg.to_dict(), "in_features": x_tr.shape[1]})
    torch.save([m.state_dict() for m in members], d / "members.pt")
    _atomic_write(
        d / "config.json",
        json.dumps({"model": model_cfg.to_dict(), "train": asdict(train_cfg)}, indent=2),
    )
    _atomic_write(d / "feature_scaler.json", json.dumps(scaler.to_dict()))
    _atomic_write(d / "target_scalers.json", json.dumps([s.to_dict() for s in t_scalers]))
    np.savez_compressed(d / "train_fp.npz", fp=prepared.fp[split.train])
    _atomic_write(
        d / "metrics.json",
        json.dumps(
            {
                "val": evaluate_matrix(y_va, ens(x_va)),
                "test": evaluate_matrix(y_te, ens(x_te)),
                "split_sizes": split.sizes(),
            },
            indent=2,
        ),
    )
    counts = {t.key: int(np.sum(~np.isnan(y_tr[:, j]))) for j, t in enumerate(TASKS)}
    card = ModelCard(
        name=name, version=version, status="candidate",
        created_at=__import__("datetime").datetime.now(__import__("datetime").UTC).isoformat(),
        dataset_sha256=prepared.manifest.get("content_sha256", ""), code_commit=git_commit(),
        n_members=n_members, seeds=seeds, param_counts=members[0].param_counts(),
        task_label_counts=counts, notes=notes,
    )  # fmt: skip
    _atomic_write(d / "card.json", card.to_json())
    return version


def _train_member(job: tuple) -> tuple[dict, dict]:
    """One ensemble member in a worker process: data comes from .npy files (not pickled), progress
    is printed as JSON lines, and the trained weights travel back as a state dict."""
    model_cfg, cfg_dict, data_dir, ck, threads, index, total = job
    torch.set_num_threads(threads)
    x_tr, y_tr, x_va, y_va = (np.load(Path(data_dir) / f"{k}.npy") for k in ("x_tr", "y_tr", "x_va", "y_va"))

    def prog(rec: dict) -> None:
        print(json.dumps({**rec, "member": index + 1, "members": total}), flush=True)

    model, res = train(ModelConfig.from_dict(model_cfg), TrainConfig(**cfg_dict), x_tr, y_tr, x_va, y_va,
                       on_progress=prog, checkpoint_path=Path(ck) if ck else None)  # fmt: skip
    return model.state_dict(), res.target_scaler.to_dict()


def _fit_members_parallel(
    model_cfg: ModelConfig, train_cfg: TrainConfig, seeds: list[int], data: tuple, checkpoint_dir: Path | None, n_jobs: int
) -> tuple[list[MultiTaskNet], list[TargetScaler]]:
    import multiprocessing
    import tempfile
    from concurrent.futures import ProcessPoolExecutor

    workers = min(n_jobs, len(seeds))
    threads = max(1, (os.cpu_count() or workers) // workers)
    with tempfile.TemporaryDirectory(prefix="hqnn-members-") as tmp:
        for k, arr in zip(("x_tr", "y_tr", "x_va", "y_va"), data, strict=True):
            np.save(Path(tmp) / f"{k}.npy", arr)
        jobs = [
            (model_cfg.to_dict(), {**asdict(train_cfg), "seed": seed}, tmp,
             str(checkpoint_dir / f"member{i}.pt") if checkpoint_dir else None, threads, i, len(seeds))
            for i, seed in enumerate(seeds)
        ]  # fmt: skip
        with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as pool:
            results = list(pool.map(_train_member, jobs))
    members, scalers = [], []
    for state, scaler in results:
        m = build_model(model_cfg)
        m.load_state_dict(state)
        m.eval()
        members.append(m)
        scalers.append(TargetScaler.from_dict(scaler))
    return members, scalers


def load_artifact(registry: Registry, name: str, version: str):
    """→ (members, target_scalers, feature_scaler, train_fp, ModelCard)"""
    d = registry.root / name / version
    cfg = json.loads((d / "config.json").read_text())
    model_cfg = ModelConfig.from_dict(cfg["model"])
    members = []
    for sd in torch.load(d / "members.pt", weights_only=True):
        m = build_model(model_cfg)
        m.load_state_dict(sd)
        m.eval()
        members.append(m)
    t_scalers = [
        TargetScaler.from_dict(s) for s in json.loads((d / "target_scalers.json").read_text())
    ]
    scaler = features.FeatureScaler.from_dict(json.loads((d / "feature_scaler.json").read_text()))
    train_fp = np.load(d / "train_fp.npz")["fp"]
    return members, t_scalers, scaler, train_fp, registry.card(name, version)
