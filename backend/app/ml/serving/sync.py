"""Keeps every API server on the same production models. The shared storage holds `models/<name>/PRODUCTION`
and `models/catalog.json`; this copies a changed pointer (and the version it names) onto this machine, so a
promotion or a newly published model takes effect everywhere without a redeploy. Stdlib only."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from app.ml.model_store import PREFIX, ensure_version

log = logging.getLogger(__name__)
CATALOG = "catalog.json"
DEFAULT_NAMES = ("hqnn", "hqnn-classical")


async def _read(storage, key: str) -> bytes | None:
    return await storage.get(key) if await storage.exists(key) else None


async def publish_pointer(storage, name: str, version: str) -> None:
    """Make `version` the production model for every server. The version's files must already be pushed."""
    await storage.put(f"{PREFIX}{name}/PRODUCTION", version.encode())


async def refresh(storage, root: Path) -> list[str]:
    """→ the "name/version" pointers that changed on this machine."""
    root = Path(root)
    names = list(DEFAULT_NAMES)
    if (catalog := await _read(storage, PREFIX + CATALOG)) is not None:
        try:
            for entry in json.loads(catalog):
                names += [n for n in (entry.get("quantum"), entry.get("classical")) if n]
            root.mkdir(parents=True, exist_ok=True)
            (root / CATALOG).write_bytes(catalog)
        except (ValueError, AttributeError, TypeError):
            log.warning("the shared model catalog is not valid; keeping the local one")
    changed = []
    for name in dict.fromkeys(names):
        shared = await _read(storage, f"{PREFIX}{name}/PRODUCTION")
        if shared is None:
            continue
        version = shared.decode().strip()
        pointer = root / name / "PRODUCTION"
        if not version or "/" in version or ".." in version or (pointer.exists() and pointer.read_text().strip() == version):
            continue
        try:
            await ensure_version(storage, root, name, version)
        except Exception:  # noqa: BLE001 - keep serving the old model rather than point at a missing one
            log.exception("could not fetch %s/%s; keeping the current model", name, version)
            continue
        pointer.parent.mkdir(parents=True, exist_ok=True)
        pointer.write_text(version)
        changed.append(f"{name}/{version}")
    return changed
