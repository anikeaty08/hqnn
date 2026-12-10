"""Classical baselines reported next to the HQNN: Random Forest, XGBoost and Chemprop (a GNN).

These are the *strong external references*; the like-for-like comparison is `classical_twin` in
model.py. Every baseline returns the same `FitResult` so the benchmark treats them uniformly."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.ml.tasks import Kind


@dataclass(slots=True)
class FitResult:
    pred_val: np.ndarray
    pred_test: np.ndarray
    n_params: int
    train_seconds: float
    infer_seconds_per_1k: float


def _timed_predict(predict, x: np.ndarray) -> tuple[np.ndarray, float]:
    t0 = time.perf_counter()
    out = predict(x)
    dt = time.perf_counter() - t0
    return out, dt / max(len(x), 1) * 1000.0


def fit_random_forest(
    kind: Kind, x_tr, y_tr, x_va, x_te, seed: int, n_estimators: int = 500
) -> FitResult:
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor

    cls = kind is Kind.CLASSIFICATION
    model = (RandomForestClassifier if cls else RandomForestRegressor)(
        n_estimators=n_estimators, n_jobs=-1, random_state=seed,
        **({"class_weight": "balanced_subsample"} if cls else {}),
    )  # fmt: skip
    t0 = time.perf_counter()
    model.fit(x_tr, y_tr)
    train_s = time.perf_counter() - t0
    pred = (lambda x: model.predict_proba(x)[:, 1]) if cls else model.predict
    if cls and len(model.classes_) < 2:  # degenerate single-class training set
        const = float(model.classes_[0])
        pred = lambda x: np.full(len(x), const)  # noqa: E731
    pv, _ = _timed_predict(pred, x_va)
    pt, ips = _timed_predict(pred, x_te)
    n_params = int(sum(t.tree_.node_count for t in model.estimators_))
    return FitResult(pv, pt, n_params, train_s, ips)


def fit_xgboost(
    kind: Kind, x_tr, y_tr, x_va, y_va, x_te, seed: int, n_estimators: int = 600
) -> FitResult:
    """Early stopping on the validation split, like the neural models."""
    import xgboost as xgb

    cls = kind is Kind.CLASSIFICATION
    if cls and len(np.unique(y_tr[~np.isnan(y_tr)])) < 2:  # degenerate training set: constant model
        const = float(np.nanmean(y_tr))
        t0 = time.perf_counter()
        pv, pt = np.full(len(x_va), const), np.full(len(x_te), const)
        return FitResult(pv, pt, 1, time.perf_counter() - t0, 0.0)
    common = dict(
        n_estimators=n_estimators, learning_rate=0.05, max_depth=6, subsample=0.8,
        colsample_bytree=0.5, random_state=seed, n_jobs=-1, early_stopping_rounds=30,
        tree_method="hist",
    )  # fmt: skip
    # AUC is undefined on a single-class validation set; fall back to log-loss for early stopping.
    metric = "auc" if cls and len(np.unique(y_va[~np.isnan(y_va)])) > 1 else "logloss"
    model = xgb.XGBClassifier(**common, eval_metric=metric) if cls else xgb.XGBRegressor(**common)
    t0 = time.perf_counter()
    model.fit(x_tr, y_tr, eval_set=[(x_va, y_va)], verbose=False)
    train_s = time.perf_counter() - t0
    pred = (lambda x: model.predict_proba(x)[:, 1]) if cls else model.predict
    pv, _ = _timed_predict(pred, x_va)
    pt, ips = _timed_predict(pred, x_te)
    n_params = int(len(model.get_booster().trees_to_dataframe()))  # total tree nodes
    return FitResult(pv, pt, n_params, train_s, ips)


def chemprop_available() -> bool:
    return shutil.which("chemprop") is not None


def fit_chemprop(
    kind: Kind, smiles_tr, y_tr, smiles_va, y_va, smiles_te, seed: int, epochs: int = 50
) -> FitResult:
    """Chemprop v2 through its CLI (a subprocess keeps its dependencies out of our process)."""
    if not chemprop_available():
        raise RuntimeError("chemprop is not installed: pip install chemprop")
    cls = kind is Kind.CLASSIFICATION
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)

        def write(name: str, smi, y=None) -> Path:
            p = tmp / name
            lines = ["smiles,y" if y is not None else "smiles"]
            lines += [f"{s},{v}" if y is not None else s for s, v in zip(smi, y if y is not None else smi, strict=True)]
            p.write_text("\n".join(lines))
            return p

        tr, va = write("train.csv", smiles_tr, y_tr), write("val.csv", smiles_va, y_va)
        te_in = write("test.csv", smiles_te)
        out = tmp / "model"
        t0 = time.perf_counter()
        subprocess.run(  # noqa: S603
            ["chemprop", "train", "--data-path", str(tr), "--separate-val-path", str(va),
             "--smiles-columns", "smiles", "--target-columns", "y",
             "--task-type", "classification" if cls else "regression",
             "--epochs", str(epochs), "--data-seed", str(seed), "--pytorch-seed", str(seed),
             "--split-sizes", "1.0", "0.0", "0.0", "--output-dir", str(out)],
            check=True, capture_output=True, text=True,
        )  # fmt: skip
        train_s = time.perf_counter() - t0

        def predict(path: Path) -> tuple[np.ndarray, float]:
            dest = tmp / f"pred_{path.stem}.csv"
            t1 = time.perf_counter()
            subprocess.run(  # noqa: S603
                ["chemprop", "predict", "--test-path", str(path), "--smiles-columns", "smiles",
                 "--model-paths", str(next(out.rglob("best*.pt"))), "--preds-path", str(dest)],
                check=True, capture_output=True, text=True,
            )  # fmt: skip
            dt = (time.perf_counter() - t1) / max(len(smiles_te), 1) * 1000.0
            return np.loadtxt(dest, delimiter=",", skiprows=1, usecols=-1, ndmin=1), dt

        pv, _ = predict(write("val_in.csv", smiles_va))
        pt, ips = predict(te_in)
        n_params = sum(p.stat().st_size for p in out.rglob("best*.pt")) // 4  # ≈ float32 count
    return FitResult(pv, pt, int(n_params), train_s, ips)
