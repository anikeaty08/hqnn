"""Phase-1 command line:  python -m app.ml.cli <command> ...

datasets                      list the registry and which task each dataset labels
build                         download → curate → merge → featurise → save
benchmark                     the formal HQNN-vs-classical study → results table
sweep                         one experiment (feature_map | qubits | layers |
                              train_fraction | noise_p)
gradvar                       barren-plateau gradient-variance check
train                         train a deep ensemble and register it as a candidate
promote                       promote a candidate if it beats production
predict                       predict SMILES with the production model
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import asdict
from pathlib import Path

from app.ml import datasets, experiments, pipeline
from app.ml.benchmark import ALL_MODELS, BenchmarkConfig, run_benchmark, save_outputs
from app.ml.circuit import CircuitConfig
from app.ml.curation import CurationConfig
from app.ml.fit import fit_ensemble
from app.ml.model import ModelConfig
from app.ml.registry import Registry
from app.ml.tasks import BENCHMARK_TASKS
from app.ml.train import TrainConfig

DEFAULT_DATA = Path("data")


def _circuit(a) -> CircuitConfig:
    return CircuitConfig(feature_map=a.feature_map, n_qubits=a.qubits, n_layers=a.layers)


def _prepared(a) -> pipeline.Prepared:
    if getattr(a, "synthetic", False):
        from app.ml.synthetic import make_prepared

        logging.warning("SYNTHETIC data: smoke run only, not a result")
        return make_prepared(a.synthetic_n)
    return pipeline.load_prepared(Path(a.data) / "prepared")


def cmd_datasets(a) -> int:
    for s in datasets.REGISTRY.values():
        print(f"{s.name:24s} {s.source:9s} → {', '.join(s.labels.values())}")
    return 0


def cmd_build(a) -> int:
    names = a.only or list(datasets.REGISTRY)
    cfg = CurationConfig(canonical_tautomer=not a.fast, n_jobs=a.jobs)
    prep = pipeline.build(
        names, Path(a.data) / "cache", Path(a.data) / "prepared", cfg, a.skip_unavailable, a.jobs
    )
    print(json.dumps({k: prep.manifest[k] for k in ("n_molecules", "content_sha256")}, indent=2))
    print(json.dumps(prep.manifest["labels_per_task"], indent=2))
    return 0


def cmd_benchmark(a) -> int:
    prep = _prepared(a)
    cfg = BenchmarkConfig(
        models=tuple(a.models),
        seeds=tuple(range(a.seeds)),
        circuit=_circuit(a),
        train=TrainConfig(
            epochs=a.epochs,
            patience=a.patience,
            batch_size=a.batch_size,
        ),
        mlflow_experiment=a.mlflow,
        max_rows=a.max_rows,
        tasks=(
            dict(BENCHMARK_TASKS) if not a.property else {p: BENCHMARK_TASKS[p] for p in a.property}
        ),
    )
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log_path = out / "runs.jsonl"  # appended after every run: a crash never loses finished work

    def on_result(r) -> None:
        print(f"{r.property:17s} {r.model:14s} seed{r.seed} {r.test}", flush=True)
        with log_path.open("a") as f:
            f.write(json.dumps(asdict(r), default=float) + "\n")

    results = run_benchmark(prep, cfg, on_result=on_result)
    summary = save_outputs(results, Path(a.out))
    print(
        summary.assign(value=lambda d: [r[r["primary"]] for _, r in d.iterrows()])[
            ["property", "model", "primary", "value", "params"]
        ].to_string()
    )
    print(f"wrote {a.out}/results.md")
    return 0


def cmd_sweep(a) -> int:
    prep = _prepared(a)
    cfg = BenchmarkConfig(
        models=("hqnn", "classical_twin"),
        seeds=tuple(range(a.seeds)),
        circuit=_circuit(a),
        train=TrainConfig(epochs=a.epochs, patience=a.patience),
    )
    values = tuple(json.loads(a.values)) if a.values else getattr(experiments, a.preset).values
    spec = experiments.SweepSpec(a.param, values, tuple(range(a.seeds)))
    res = experiments.run_sweep(prep, a.property, BENCHMARK_TASKS[a.property], spec, cfg)
    from app.ml.benchmark import to_frame

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    df = to_frame(res)
    df.to_csv(out / f"sweep_{a.param}.csv", index=False)
    print(
        df.groupby([f"var_{a.param}", "model"])
        .mean(numeric_only=True)
        .filter(like="test_")
        .to_string()
    )
    return 0


def cmd_gradvar(a) -> int:
    for q in a.qubits_list:
        for row in experiments.gradient_variance(q, tuple(a.depths)):
            print(row)
    return 0


def cmd_train(a) -> int:
    prep = _prepared(a)
    reg = Registry(Path(a.registry))
    existing = reg.versions(a.name)
    if existing and not a.force:
        production = reg.production_version(a.name)
        selected = production or existing[-1]
        print(
            f"model {a.name}/{selected} already exists; reusing it "
            "(pass --force to train another version)"
        )
        return 0
    base = ModelConfig(
        in_features=0, core="quantum" if not a.classical else "classical", circuit=_circuit(a), dropout=a.dropout
    )
    v = fit_ensemble(
        prep,
        reg,
        a.name,
        base,
        TrainConfig(
            epochs=a.epochs, patience=a.patience, seed=a.seed, batch_size=a.batch_size, lr=a.lr,
            task_weighting=a.task_weighting, weight_decay=a.weight_decay, lr_schedule=a.lr_schedule,
        ),
        n_members=a.members,
        on_progress=print,
        checkpoint_dir=Path(a.checkpoint_dir) / a.name,
        n_jobs=a.jobs,
    )
    print("candidate version:", v)
    return 0


def cmd_promote(a) -> int:
    d = Registry(Path(a.registry)).promote(a.name, a.version, override=a.override)
    print(json.dumps(d.as_dict(), indent=2))
    return 0 if d.promote else 2


def cmd_predict(a) -> int:
    from app.ml.inference import InferenceEngine

    eng = InferenceEngine(Path(a.registry), a.name)
    for p in eng.predict(a.smiles):
        print(
            json.dumps(
                {
                    "smiles": p.smiles,
                    "in_domain": p.in_domain,
                    "version": p.model_version,
                    "warnings": p.warnings,
                    "tasks": {k: round(v.value, 3) for k, v in p.tasks.items()},
                }
            )
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    # Windows may default redirected output to cp1252. Phase-1 reports contain scientific Unicode
    # (for example mean ± std), so make every CLI command safe without requiring `python -X utf8`.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(
        prog="app.ml.cli", description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, circuit=True, data=True):
        if data:
            sp.add_argument("--data", default=str(DEFAULT_DATA))
            sp.add_argument(
                "--synthetic", action="store_true", help="smoke-test data; never a result"
            )
            sp.add_argument("--synthetic-n", type=int, default=300)
        if circuit:
            sp.add_argument("--feature-map", default="angle")
            sp.add_argument("--qubits", type=int, default=8)
            sp.add_argument("--layers", type=int, default=2)
        sp.add_argument("--epochs", type=int, default=60)
        sp.add_argument("--patience", type=int, default=10)

    s = sub.add_parser("datasets")
    s.set_defaults(fn=cmd_datasets)  # noqa: E702
    s = sub.add_parser("build")
    s.set_defaults(fn=cmd_build)  # noqa: E702
    s.add_argument("--data", default=str(DEFAULT_DATA))
    s.add_argument("--only", nargs="*")  # noqa: E702
    s.add_argument("--fast", action="store_true", help="skip canonical-tautomer step")
    s.add_argument("--jobs", type=int, default=1)
    s.add_argument("--skip-unavailable", action="store_true")  # noqa: E702
    s = sub.add_parser("benchmark")
    s.set_defaults(fn=cmd_benchmark)
    common(s)  # noqa: E702
    s.add_argument("--models", nargs="+", default=list(ALL_MODELS), choices=ALL_MODELS)
    s.add_argument("--seeds", type=int, default=5)
    s.add_argument("--property", nargs="*", choices=list(BENCHMARK_TASKS))  # noqa: E702
    s.add_argument("--mlflow")
    s.add_argument("--out", default="results/benchmark")  # noqa: E702
    s.add_argument("--batch-size", type=int, default=64)
    s.add_argument("--max-rows", type=int)  # noqa: E702
    s = sub.add_parser("sweep")
    s.set_defaults(fn=cmd_sweep)
    common(s)  # noqa: E702
    s.add_argument("--param", required=True, choices=experiments.SWEEPABLE)
    s.add_argument("--preset", default="FEATURE_MAP_ABLATION")
    s.add_argument("--values", help="JSON list")  # noqa: E702
    s.add_argument("--property", default="toxicity", choices=list(BENCHMARK_TASKS))
    s.add_argument("--seeds", type=int, default=5)
    s.add_argument("--out", default="results/sweeps")  # noqa: E702
    s = sub.add_parser("gradvar")
    s.set_defaults(fn=cmd_gradvar)  # noqa: E702
    s.add_argument("--qubits-list", type=int, nargs="+", default=[4, 8])
    s.add_argument("--depths", type=int, nargs="+", default=[1, 2, 4, 8, 16])  # noqa: E702
    s = sub.add_parser("train")
    s.set_defaults(fn=cmd_train)
    common(s)  # noqa: E702
    s.add_argument("--registry", default="models")
    s.add_argument("--name", default="hqnn")  # noqa: E702
    s.add_argument("--members", type=int, default=5)
    s.add_argument("--seed", type=int, default=0)  # noqa: E702
    s.add_argument("--checkpoint-dir", default="checkpoints")
    s.add_argument("--force", action="store_true", help="train a new version even if one exists")
    s.add_argument("--classical", action="store_true")
    s.add_argument("--batch-size", type=int, default=64)
    s.add_argument("--lr", type=float, default=1e-3)
    s.add_argument("--task-weighting", choices=("uniform", "inv_sqrt"), default="uniform")
    s.add_argument("--jobs", type=int, default=1, help="train ensemble members in parallel processes")
    s.add_argument("--dropout", type=float, default=0.1)
    s.add_argument("--weight-decay", type=float, default=1e-5)
    s.add_argument("--lr-schedule", choices=("constant", "plateau"), default="constant")
    s = sub.add_parser("promote")
    s.set_defaults(fn=cmd_promote)  # noqa: E702
    s.add_argument("--registry", default="models")
    s.add_argument("--name", default="hqnn")  # noqa: E702
    s.add_argument("version")
    s.add_argument("--override", action="store_true")  # noqa: E702
    s = sub.add_parser("predict")
    s.set_defaults(fn=cmd_predict)  # noqa: E702
    s.add_argument("--registry", default="models")
    s.add_argument("--name", default="hqnn")
    s.add_argument("smiles", nargs="+")  # noqa: E702

    a = p.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if a.verbose else logging.WARNING, format="%(levelname)s %(message)s"
    )
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
