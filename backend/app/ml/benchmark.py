"""The formal HQNN-vs-classical study (hqnn.md "Benchmark protocol").

For each of the five assigned properties: scaffold split 80/10/10 (seeded), five seeds, every
model, reported as mean ± std together with parameter count, training time, inference time and
calibration. Every run is logged to MLflow (when configured) with the dataset hash, split seed,
code commit and full config, so any number can be rebuilt."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml import baselines, features, metrics
from app.ml.circuit import CircuitConfig
from app.ml.fit import git_commit
from app.ml.model import ModelConfig, build_model, classical_twin
from app.ml.pipeline import Prepared, task_split
from app.ml.splits import subsample_train
from app.ml.tasks import BENCHMARK_TASKS, TASK_BY_KEY, TASKS, Kind
from app.ml.train import TrainConfig, predict, train

log = logging.getLogger(__name__)

NEURAL = ("hqnn", "classical_twin")
EXTERNAL = ("rf", "xgboost", "chemprop")
ALL_MODELS = (*NEURAL, *EXTERNAL)


@dataclass(slots=True)
class BenchmarkConfig:
    models: tuple[str, ...] = ALL_MODELS
    tasks: dict[str, str] = field(default_factory=lambda: dict(BENCHMARK_TASKS))
    seeds: tuple[int, ...] = (0, 1, 2, 3, 4)
    circuit: CircuitConfig = field(default_factory=CircuitConfig)
    train: TrainConfig = field(default_factory=TrainConfig)
    train_fraction: float = 1.0
    max_rows: int | None = None  # cap very large datasets with a fixed subsample
    mlflow_experiment: str | None = None
    skip_unavailable: bool = True  # skip chemprop when it is not installed, but say so

    def __post_init__(self) -> None:
        unknown = set(self.models) - set(ALL_MODELS)
        if unknown:
            raise ValueError(f"unknown models: {sorted(unknown)}")
        bad = [t for t in self.tasks.values() if t not in TASK_BY_KEY]
        if bad:
            raise ValueError(f"unknown tasks: {bad}")
        if len(self.seeds) < 2:
            raise ValueError("report mean ± std over several seeds (the protocol uses five)")


@dataclass(slots=True)
class RunResult:
    property: str
    task: str
    model: str
    seed: int
    n_train: int
    n_val: int
    n_test: int
    test: dict[str, float]
    val: dict[str, float]
    n_params: int
    train_seconds: float
    infer_ms_per_1k: float
    variant: dict = field(default_factory=dict)  # sweep coordinates (feature_map, qubits, ...)
    curve: list[dict] = field(default_factory=list)  # live loss curve

    def flat(self) -> dict:
        row = {k: v for k, v in asdict(self).items() if k not in ("test", "val", "variant", "curve")}
        row.update({f"test_{k}": v for k, v in self.test.items()})
        row.update({f"val_{k}": v for k, v in self.val.items()})
        row.update({f"var_{k}": v for k, v in self.variant.items()})
        return row


def _single_task_matrix(prepared: Prepared, task: str, rows: np.ndarray) -> np.ndarray:
    y = np.full((len(rows), len(TASKS)), np.nan, dtype=np.float32)
    j = next(i for i, t in enumerate(TASKS) if t.key == task)
    y[:, j] = prepared.table[task].to_numpy(dtype=np.float32)[rows]
    return y


def run_single(
    prepared: Prepared,
    property_name: str,
    task: str,
    model: str,
    seed: int,
    cfg: BenchmarkConfig,
    circuit: CircuitConfig | None = None,
    train_fraction: float | None = None,
    variant: dict | None = None,
    on_progress: Callable[[dict], None] | None = None,
) -> RunResult:
    """One (task, model, seed) run. The seed controls both the scaffold split and initialisation,
    so the five seeds give five different, reproducible train/val/test partitions."""
    kind = TASK_BY_KEY[task].kind
    sp = task_split(prepared, task, seed, cfg.max_rows)
    train_rows = subsample_train(sp.train, train_fraction or cfg.train_fraction, seed)
    scaler = features.FeatureScaler.fit(prepared.desc[train_rows])

    def x_of(rows: np.ndarray) -> np.ndarray:
        return features.combine(scaler.transform(prepared.desc[rows]), prepared.fp[rows])

    x_tr, x_va, x_te = x_of(train_rows), x_of(sp.val), x_of(sp.test)
    col = prepared.table[task].to_numpy(dtype=np.float32)
    y_tr, y_va, y_te = col[train_rows], col[sp.val], col[sp.test]

    curve: list[dict] = []
    if model in NEURAL:
        base = ModelConfig(in_features=x_tr.shape[1], circuit=circuit or cfg.circuit)
        mcfg = base if model == "hqnn" else classical_twin(base)
        tcfg = TrainConfig(**{**asdict(cfg.train), "seed": seed})
        net, res = train(
            mcfg, tcfg, x_tr, _single_task_matrix(prepared, task, train_rows),
            x_va, _single_task_matrix(prepared, task, sp.val),
            on_progress=lambda r: (curve.append(r), on_progress(r) if on_progress else None),
        )  # fmt: skip
        j = next(i for i, t in enumerate(TASKS) if t.key == task)
        pv = predict(net, x_va, res.target_scaler)[:, j]
        t0 = time.perf_counter()
        pt = predict(net, x_te, res.target_scaler)[:, j]
        ips = (time.perf_counter() - t0) / max(len(x_te), 1) * 1000.0
        n_params, train_s = net.param_counts()["total"], res.train_seconds
    elif model == "rf":
        r = baselines.fit_random_forest(kind, x_tr, y_tr, x_va, x_te, seed)
        pv, pt, n_params, train_s, ips = r.pred_val, r.pred_test, r.n_params, r.train_seconds, r.infer_seconds_per_1k
    elif model == "xgboost":
        r = baselines.fit_xgboost(kind, x_tr, y_tr, x_va, y_va, x_te, seed)
        pv, pt, n_params, train_s, ips = r.pred_val, r.pred_test, r.n_params, r.train_seconds, r.infer_seconds_per_1k
    else:  # chemprop
        smi = prepared.table["smiles"].to_numpy()
        r = baselines.fit_chemprop(kind, smi[train_rows], y_tr, smi[sp.val], y_va, smi[sp.test], seed)
        pv, pt, n_params, train_s, ips = r.pred_val, r.pred_test, r.n_params, r.train_seconds, r.infer_seconds_per_1k

    return RunResult(
        property_name, task, model, seed, len(train_rows), len(sp.val), len(sp.test),
        metrics.evaluate_task(kind.value, y_te, pt), metrics.evaluate_task(kind.value, y_va, pv),
        int(n_params), float(train_s), float(ips), variant or {}, curve,
    )  # fmt: skip


def _log_mlflow(prepared: Prepared, cfg: BenchmarkConfig, r: RunResult) -> None:
    if not cfg.mlflow_experiment:
        return
    try:
        import mlflow
    except ImportError:
        log.warning("mlflow not installed; skipping tracking")
        return
    mlflow.set_experiment(cfg.mlflow_experiment)
    with mlflow.start_run(run_name=f"{r.property}/{r.model}/seed{r.seed}"):
        mlflow.log_params({
            "property": r.property, "task": r.task, "model": r.model, "seed": r.seed,
            "dataset_sha256": prepared.manifest.get("content_sha256", ""), "code_commit": git_commit(),
            "split_seed": r.seed, "n_train": r.n_train, "circuit": str(cfg.circuit.to_dict()),
            **{f"variant_{k}": v for k, v in r.variant.items()},
        })  # fmt: skip
        mlflow.log_metrics({**{f"test_{k}": v for k, v in r.test.items() if v == v},
                            **{f"val_{k}": v for k, v in r.val.items() if v == v},
                            "n_params": r.n_params, "train_seconds": r.train_seconds,
                            "infer_ms_per_1k": r.infer_ms_per_1k})  # fmt: skip
        for rec in r.curve:
            mlflow.log_metrics({"train_loss": rec["train_loss"], "val_loss": rec["val_loss"]}, step=rec["epoch"])


def run_benchmark(
    prepared: Prepared, cfg: BenchmarkConfig, on_result: Callable[[RunResult], None] | None = None
) -> list[RunResult]:
    results: list[RunResult] = []
    models = list(cfg.models)
    if "chemprop" in models and not baselines.chemprop_available():
        if not cfg.skip_unavailable:
            raise RuntimeError("chemprop requested but not installed")
        log.warning("chemprop is not installed: it is omitted from this table")
        models.remove("chemprop")
    for prop, task in cfg.tasks.items():
        if prepared.table[task].notna().sum() < 50:
            raise ValueError(f"too few labels for {prop} ({task}): {int(prepared.table[task].notna().sum())}")
        for model in models:
            for seed in cfg.seeds:
                log.info("benchmark %s / %s / seed %d", prop, model, seed)
                r = run_single(prepared, prop, task, model, seed, cfg)
                results.append(r)
                _log_mlflow(prepared, cfg, r)
                if on_result:
                    on_result(r)
    return results


def to_frame(results: list[RunResult]) -> pd.DataFrame:
    return pd.DataFrame([r.flat() for r in results])


def primary_metric_for(task: str) -> str:
    return metrics.PRIMARY_METRIC[TASK_BY_KEY[task].kind.value]


def summarise(results: list[RunResult]) -> pd.DataFrame:
    """Mean ± std over seeds per (property, model), with the cost columns the protocol requires."""
    rows = []
    df = to_frame(results)
    for (prop, task, model), g in df.groupby(["property", "task", "model"], sort=False):
        kind = TASK_BY_KEY[task].kind
        row = {"property": prop, "task": task, "model": model, "seeds": len(g)}
        for m in ("roc_auc", "ece", "accuracy") if kind is Kind.CLASSIFICATION else ("rmse", "r2", "mae"):
            ms = metrics.mean_std(g[f"test_{m}"])
            row[m] = str(ms)
            row[f"{m}_mean"] = ms.mean
            row[f"{m}_std"] = ms.std
        row["params"] = int(g["n_params"].median())
        row["train_s"] = round(float(g["train_seconds"].mean()), 1)
        row["infer_ms_per_1k"] = round(float(g["infer_ms_per_1k"].mean()), 2)
        pm = primary_metric_for(task)
        row["primary"] = pm
        row["acc_per_kparam"] = (
            row[f"{pm}_mean"] / (row["params"] / 1000) if pm in metrics.HIGHER_IS_BETTER and row["params"] else float("nan")
        )
        rows.append(row)
    return pd.DataFrame(rows)


def results_markdown(summary: pd.DataFrame) -> str:
    """The HQNN-vs-classical results table (phase-1 deliverable). Reports losses as plainly as
    wins: hqnn.md says the HQNN may not beat XGBoost and the report must say so."""
    lines = ["| Property | Task | Model | Primary metric | Params | Train s | Infer ms/1k |", "|---|---|---|---|---:|---:|---:|"]
    for _, r in summary.iterrows():
        lines.append(
            f"| {r['property']} | `{r['task']}` | {r['model']} | {r['primary'].upper()} {r[r['primary']]} | "
            f"{r['params']:,} | {r['train_s']} | {r['infer_ms_per_1k']} |"
        )
    return "\n".join(lines)


def verdicts(summary: pd.DataFrame) -> list[str]:
    """Plain-language statement per property of how the HQNN did against each baseline."""
    out = []
    for prop, g in summary.groupby("property", sort=False):
        if "hqnn" not in set(g["model"]):
            continue
        pm = g["primary"].iloc[0]
        better_high = pm in metrics.HIGHER_IS_BETTER
        h = g[g["model"] == "hqnn"].iloc[0]
        for _, o in g[g["model"] != "hqnn"].iterrows():
            diff = h[f"{pm}_mean"] - o[f"{pm}_mean"]
            win = diff > 0 if better_high else diff < 0
            noise = max(h[f"{pm}_std"], o[f"{pm}_std"])
            tag = "within noise of" if abs(diff) <= noise else ("beats" if win else "trails")
            out.append(f"{prop}: HQNN {tag} {o['model']} ({pm} {h[pm]} vs {o[pm]}; "
                       f"{h['params']:,} vs {o['params']:,} params)")  # fmt: skip
    return out


def save_outputs(results: list[RunResult], out_dir: Path) -> pd.DataFrame:
    out_dir.mkdir(parents=True, exist_ok=True)
    to_frame(results).to_csv(out_dir / "runs.csv", index=False)
    summary = summarise(results)
    summary.to_csv(out_dir / "summary.csv", index=False)
    (out_dir / "results.md").write_text(results_markdown(summary) + "\n\n" + "\n".join(f"- {v}" for v in verdicts(summary)) + "\n")
    return summary
