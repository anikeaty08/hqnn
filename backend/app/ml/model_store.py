"""Trained models in shared storage.

A training job runs in its own container on AWS and its registry folder disappears with it. So the job
uploads each finished model version here, and the API (a different container) downloads it the first time
anyone tests it. Stdlib only: the lean API image can import this."""

from __future__ import annotations

import json
from pathlib import Path

from app.core.errors import Invalid

PREFIX = "models/"
INDEX = "INDEX.json"  # uploaded last: a version without it is not complete
SYNCED = ".synced"


def _key(name: str, version: str, rel: str) -> str:
    return f"{PREFIX}{name}/{version}/{rel}"


async def push_version(storage, root: Path, name: str, version: str) -> int:
    """Upload every file of one registry version. Returns the number of files."""
    base = Path(root) / name / version
    rels = [p.relative_to(base).as_posix() for p in sorted(base.rglob("*")) if p.is_file()]
    for rel in rels:
        await storage.put(_key(name, version, rel), (base / rel).read_bytes())
    await storage.put(_key(name, version, INDEX), json.dumps(rels).encode(), "application/json")
    return len(rels)


async def ensure_version(storage, root: Path, name: str, version: str) -> Path:
    """Make one registry version present on this machine, downloading it from storage if needed."""
    base = Path(root) / name / version
    if (base / SYNCED).exists():
        return base
    if not await storage.exists(_key(name, version, INDEX)):
        if base.is_dir() and any(base.iterdir()):  # a model trained on this very machine (local development)
            return base
        raise Invalid("this trained model is not in storage (the run may predate model saving); train it again")
    rels = json.loads(await storage.get(_key(name, version, INDEX)))
    for rel in rels:
        if ".." in Path(rel).parts or rel.startswith("/"):
            raise Invalid("corrupt model index")
        dest = base / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(await storage.get(_key(name, version, rel)))
    (base / SYNCED).write_text("1")  # written last, so a half-downloaded folder is retried
    return base
