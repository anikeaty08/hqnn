"""Quantum Lab training: the quantum model and its classical twin from one run.

Progress is `{epoch, total_epochs, train_loss, val_loss}` so the Lab draws a live loss curve. Spot
reclaims resume from the per-epoch checkpoint (jobs.md)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from sqlalchemy import select

from app.config import get_settings
from app.core.errors import Invalid
from app.core.db import session_scope
from app.jobs.runner import JobCancelled, JobContext, handles
from app.ml import circuit as circ
from app.ml.fit import fit_ensemble
from app.ml.metrics import HIGHER_IS_BETTER, PRIMARY_METRIC
from app.ml.model import ModelConfig, classical_twin
from app.ml.pipeline import load_prepared
from app.ml.model_store import push_version
from app.ml.registry import Registry
from app.ml.tasks import TASK_BY_KEY
from app.ml.train import TrainConfig
from app.models.jobs import TrainingRun
from app.services.quantum import HARDWARE_MAX_SAMPLES, LabConfig


def registry_root() -> Path:
    s = get_settings()
    return Path(s.registry_dir or Path(s.local_storage_dir) / "models")


def _primary(metrics: dict, prop: str) -> float | None:
    kind = TASK_BY_KEY[prop].kind.value
    return (metrics.get(prop) or {}).get(PRIMARY_METRIC[kind])


PREPARED_FILES = ("molecules.csv.gz", "features.npz", "manifest.json")
PREPARED_KEY_PREFIX = "datasets/prepared/"  # where the prepared dataset is published in the app's storage bucket


async def ensure_prepared(storage, prepared_dir: Path) -> None:
    """The prepared training dataset (38 MB), fetched from storage the first time a worker needs it."""
    if (prepared_dir / "molecules.csv.gz").exists():
        return
    if not await storage.exists(PREPARED_KEY_PREFIX + "molecules.csv.gz"):
        raise Invalid("Training needs the prepared molecule dataset, and it is not installed on this server.")
    prepared_dir.mkdir(parents=True, exist_ok=True)
    for name in sorted(PREPARED_FILES, key=lambda n: n == "molecules.csv.gz"):  # molecules.csv.gz last: its presence means the set is complete
        (prepared_dir / name).write_bytes(await storage.get(PREPARED_KEY_PREFIX + name))


@handles("training")
async def run(ctx: JobContext) -> dict:
    lab = LabConfig(**ctx.payload["lab"])
    lab.validate()
    prepared_dir = Path(get_settings().prepared_dir)
    await ensure_prepared(ctx.storage, prepared_dir)
    prepared = load_prepared(prepared_dir)
    if lab.focus:  # only this property's labels, so only the molecules that have one: minutes instead of hours
        prepared = focus_on(prepared, lab.property_key)
    if lab.backend == "real_hardware":  # a small demonstration subset only
        import numpy as np

        keep = np.flatnonzero(prepared.table[lab.property_key].notna().to_numpy())[:HARDWARE_MAX_SAMPLES * 2]
        prepared = _subset(prepared, keep)
    loop = asyncio.get_running_loop()
    registry = Registry(registry_root())
    base = ModelConfig(in_features=0, circuit=lab.circuit())
    tcfg = TrainConfig(epochs=lab.epochs, seed=lab.seed, batch_size=32 if lab.backend == "real_hardware" else 64)
    cancelled = {"v": False}

    def make_progress(label: str):
        def cb(rec: dict) -> None:
            asyncio.run_coroutine_threadsafe(ctx.progress(0.0 if rec["total_epochs"] == 0 else 100.0 * rec["epoch"] / rec["total_epochs"] / 2 + (50.0 if label == "classical" else 0.0),
                                                           {**rec, "model": label}), loop).result(timeout=60)  # fmt: skip
        return cb

    def poll_cancel() -> bool:
        cancelled["v"] = cancelled["v"] or asyncio.run_coroutine_threadsafe(ctx.cancelled(), loop).result(timeout=30)
        return cancelled["v"]

    results: dict[str, dict] = {}
    for label, cfg in (("quantum", base), ("classical", classical_twin(base))):
        name = "hqnn" if label == "quantum" else "hqnn-classical"  # registry names; classical is always trained alongside
        try:
            version = await asyncio.to_thread(
                fit_ensemble, prepared, registry, name, cfg, tcfg, lab.members, None, lab.seed, make_progress(label),
                registry_root() / "_ckpt" / f"{ctx.job_id}-{label}", f"lab run {ctx.job_id}", lab.train_fraction, poll_cancel,
            )  # fmt: skip
        except InterruptedError as exc:
            raise JobCancelled from exc
        metrics = Registry(registry_root()).metrics(name, version)
        card = registry.card(name, version)
        results[label] = {"version": version, "primary": _primary(metrics, lab.property_key), "task_metrics": metrics.get(lab.property_key, {}),
                          "params": card.param_counts, "n_members": card.n_members}  # fmt: skip
        circuit_stats = circ.circuit_stats(lab.circuit())
    summary = {"quantum": results["quantum"], "classical": results["classical"], "property": lab.property_key, "circuit": circuit_stats,
               "registry_version": results["quantum"]["version"], "classical_registry_version": results["classical"]["version"],
               "primary_metric": PRIMARY_METRIC[TASK_BY_KEY[lab.property_key].kind.value],
               "higher_is_better": PRIMARY_METRIC[TASK_BY_KEY[lab.property_key].kind.value] in HIGHER_IS_BETTER}  # fmt: skip
    for label, name in (('quantum', 'hqnn'), ('classical', 'hqnn-classical')):  # keep the models: this container is gone when the job ends
        await push_version(ctx.storage, registry_root(), name, results[label]['version'])
    async with session_scope() as db:
        tr = (await db.execute(select(TrainingRun).where(TrainingRun.job_id == ctx.job_id))).scalar_one()
        tr.metrics = summary
    return {"result_url": f"/quantum/runs/{tr.id}", **{k: summary[k] for k in ("property", "primary_metric")}, "quantum": summary["quantum"]["primary"], "classical": summary["classical"]["primary"]}


def focus_on(prepared, property_key: str):
    import numpy as np

    rows = np.flatnonzero(prepared.table[property_key].notna().to_numpy())
    out = _subset(prepared, rows)
    for key in TASK_BY_KEY:
        if key != property_key and key in out.table:
            out.table[key] = np.nan
    return out


def _subset(prepared, rows):
    from app.ml.pipeline import Prepared

    return Prepared(prepared.table.iloc[rows].reset_index(drop=True), prepared.desc[rows], prepared.fp[rows], {**prepared.manifest, "subset": True})

