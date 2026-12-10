"""Phase-1 data pipeline: fetch → curate → merge → featurise → scaffold split → save.

The output directory is self-describing (`manifest.json`) and content-addressed, so a benchmark
number always names the exact data it was computed on."""

from __future__ import annotations

import hashlib
import json
import logging
import platform
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml import curation, datasets, features, splits
from app.ml.tasks import TASK_KEYS

log = logging.getLogger(__name__)


@dataclass(slots=True)
class Prepared:
    """A multi-task table plus aligned features, ready for training."""

    table: pd.DataFrame  # inchikey, smiles, scaffold, <47 task columns>
    desc: np.ndarray  # raw (unscaled) descriptors
    fp: np.ndarray
    manifest: dict

    @property
    def labels(self) -> np.ndarray:
        return self.table[list(TASK_KEYS)].to_numpy(dtype=np.float32)


def fetch_and_curate(
    names: list[str],
    cache_dir: Path,
    cfg: curation.CurationConfig = curation.CurationConfig(),
    skip_unavailable: bool = False,
) -> tuple[dict[str, pd.DataFrame], dict]:
    """Download (or read from cache) and curate each named dataset."""
    curated: dict[str, pd.DataFrame] = {}
    meta: dict[str, dict] = {}
    pooled: list[str] = []
    ordered = [n for n in names if n != "qed"] + (["qed"] if "qed" in names else [])
    for name in ordered:
        spec = datasets.REGISTRY[name]
        try:
            raw = datasets.load_raw(spec, cache_dir, pooled_smiles=pooled or None)
        except datasets.DatasetError as exc:
            if skip_unavailable:
                log.warning("skipping %s: %s", name, exc)
                meta[name] = {"skipped": str(exc)}
                continue
            raise
        df, report = curation.curate(raw.frame, name, spec.max_spread, cfg)
        curated[name] = df
        meta[name] = {"version": raw.version, "report": report.as_dict(), "notes": spec.notes}
        pooled.extend(df["smiles"].tolist())
        log.info("%s: %d → %d molecules", name, report.rows_in, report.rows_out)
    return curated, meta


def build(
    names: list[str],
    cache_dir: Path,
    out_dir: Path,
    cfg: curation.CurationConfig = curation.CurationConfig(),
    skip_unavailable: bool = False,
    n_jobs: int = 1,
) -> Prepared:
    curated, meta = fetch_and_curate(names, cache_dir, cfg, skip_unavailable)
    table = curation.merge_multitask(curated)
    for t in TASK_KEYS:
        if t not in table.columns:
            table[t] = np.nan
    table["scaffold"] = splits.scaffolds_of(table["smiles"].tolist())
    desc, fp, ok = features.featurise(table["smiles"].tolist(), n_jobs=n_jobs)
    table, desc, fp = table.loc[ok].reset_index(drop=True), desc[ok], fp[ok]

    out_dir.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_dir / "molecules.csv.gz", index=False)
    np.savez_compressed(out_dir / "features.npz", desc=desc, fp=fp)
    content_hash = hashlib.sha256(
        pd.util.hash_pandas_object(table, index=False).values.tobytes()
    ).hexdigest()
    import rdkit

    manifest = {
        "created_at": datetime.now(UTC).isoformat(),
        "content_sha256": content_hash,
        "n_molecules": len(table),
        "labels_per_task": {t: int(table[t].notna().sum()) for t in TASK_KEYS},
        "curation_config": asdict(cfg),
        "datasets": meta,
        "rdkit": rdkit.__version__,
        "python": platform.python_version(),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
    return Prepared(table, desc, fp, manifest)


def load_prepared(out_dir: Path) -> Prepared:
    table = pd.read_csv(out_dir / "molecules.csv.gz", keep_default_na=True)
    table["scaffold"] = table["scaffold"].fillna("")  # acyclic molecules have scaffold ''
    arr = np.load(out_dir / "features.npz")
    manifest = json.loads((out_dir / "manifest.json").read_text())
    return Prepared(table, arr["desc"], arr["fp"], manifest)


def global_split(prepared: Prepared, seed: int = 0) -> splits.Split:
    """One scaffold split over the pooled molecules, shared by every task so no task sees a test
    molecule's scaffold in training."""
    sp = splits.scaffold_split(prepared.table["scaffold"].tolist(), seed=seed)
    splits.assert_no_scaffold_leakage(prepared.table["scaffold"].tolist(), sp)
    return sp


def task_split(prepared: Prepared, task: str, seed: int = 0, max_rows: int | None = None) -> splits.Split:
    """Scaffold split restricted to molecules labelled for `task` (benchmark protocol 80/10/10).

    `max_rows` caps a very large dataset (e.g. the pooled QED set) with a *fixed* random subsample
    shared by every seed, so seeds differ only in split and initialisation. Returned indices
    point into `prepared.table`."""
    idx = np.flatnonzero(prepared.table[task].notna().to_numpy())
    if max_rows and len(idx) > max_rows:
        idx = np.sort(np.random.default_rng(12345).choice(idx, size=max_rows, replace=False))
    scaf = prepared.table["scaffold"].to_numpy()[idx].tolist()
    sp = splits.scaffold_split(scaf, seed=seed)
    splits.assert_no_scaffold_leakage(scaf, sp)
    return splits.Split(idx[sp.train], idx[sp.val], idx[sp.test])
