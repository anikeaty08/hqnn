"""Keep the database's model rows (`ml_models`) in step with the file registry's production pointers.

The registry on disk (or S3) is where weights live and where `PRODUCTION` says which version serves.
Prediction runs link to an `ml_models` row so every stored number names the model that produced it.
Models promoted outside the Quantum Lab (the offline training run) have no row until this runs; it is
idempotent and runs at API start-up, and by hand with `python -m app.ml.register`."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from app.config import get_settings
from app.core.db import session_scope
from app.models.ml import MLModel

log = logging.getLogger(__name__)
NAMES = {"hqnn": "hqnn", "hqnn-classical": "classical_twin"}  # registry name → kind


def registry_root() -> Path:
    s = get_settings()
    return Path(s.registry_dir or Path(s.local_storage_dir) / "models")


def _summary(metrics_path: Path) -> dict:
    """Mean held-out scores, stored with the row so the API can show them without reading files."""
    if not metrics_path.exists():
        return {}
    m = json.loads(metrics_path.read_text())
    out = {}
    for split in ("val", "test"):
        tasks = m.get(split) or {}
        aucs = [v["roc_auc"] for v in tasks.values() if v and "roc_auc" in v]
        r2s = [v["r2"] for v in tasks.values() if v and "r2" in v]
        out[split] = {"tasks": len(tasks), "mean_roc_auc": round(sum(aucs) / len(aucs), 4) if aucs else None,
                      "mean_r2": round(sum(r2s) / len(r2s), 4) if r2s else None}  # fmt: skip
    return out


async def sync() -> list[str]:
    """→ the "name/version" rows created or promoted. Older production rows of a name are archived."""
    root, changed = registry_root(), []
    async with session_scope() as db:
        for name, kind in NAMES.items():
            pointer = root / name / "PRODUCTION"
            if not pointer.exists():
                continue
            version = pointer.read_text().strip()
            row = (await db.execute(select(MLModel).where(MLModel.name == name, MLModel.version == version))).scalar_one_or_none()
            if row is not None and row.status == "production":
                continue
            now = datetime.now(UTC)
            for old in (await db.execute(select(MLModel).where(MLModel.name == name, MLModel.status == "production"))).scalars():
                old.status, old.archived_at = "archived", now
            if row is None:
                row = MLModel(name=name, version=version, kind=kind, artifact_uri=str(root / name / version),
                              metrics=_summary(root / name / version / "metrics.json"))  # fmt: skip
                db.add(row)
            row.status, row.promoted_at, row.archived_at = "production", now, None
            changed.append(f"{name}/{version}")
    return changed


if __name__ == "__main__":
    print(asyncio.run(sync()) or "already in step")
