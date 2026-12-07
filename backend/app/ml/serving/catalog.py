"""The prediction models a person can pick.

"standard" is built in. A new model is added without touching code or screens: publish its quantum and
classical registries next to the others and list it in `<registry root>/catalog.json`:

    [{"id": "extended", "name": "Extended", "description": "...", "quantum": "hqnn-ext",
      "classical": "hqnn-ext-classical", "beta": true}]

It appears in the picker once its quantum registry has a PRODUCTION version. Models in a different file
format need an engine of their own, registered in `ENGINES`."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.core.errors import Invalid

log = logging.getLogger(__name__)
DEFAULT_ID = "standard"
VARIANTS = ("quantum", "classical")


@dataclass(frozen=True, slots=True)
class ModelSpec:
    id: str
    name: str
    description: str
    quantum: str  # registry name of the quantum ensemble
    classical: str | None = None  # its matched classical twin
    beta: bool = False
    engine: str = "standard"

    def registry(self, variant: str) -> str | None:
        return self.quantum if variant == "quantum" else self.classical


STANDARD = ModelSpec(DEFAULT_ID, "Standard", "The platform's model: 47 endpoints across safety, absorption, metabolism, properties and activity.",
                     "hqnn", "hqnn-classical")  # fmt: skip


def _standard_engine(root: Path, registry_name: str) -> Any:
    from app.ml.inference import InferenceEngine

    return InferenceEngine(root, registry_name)


ENGINES: dict[str, Callable[[Path, str], Any]] = {"standard": _standard_engine}


def registry_root() -> Path:
    s = get_settings()
    return Path(s.registry_dir or Path(s.local_storage_dir) / "models")


def production_version(registry_name: str) -> str | None:
    try:
        return (registry_root() / registry_name / "PRODUCTION").read_text().strip() or None
    except OSError:
        return None


def _extra() -> list[ModelSpec]:
    path = registry_root() / "catalog.json"
    if not path.exists():
        return []
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
        specs = [ModelSpec(**e) for e in entries]
    except (OSError, ValueError, TypeError):
        log.exception("ignoring an unreadable model catalog at %s", path)
        return []
    return [s for s in specs if s.id != DEFAULT_ID and s.engine in ENGINES and production_version(s.quantum)]


def models() -> list[ModelSpec]:
    return [STANDARD, *_extra()]


def require_model(model_id: str | None) -> ModelSpec:
    wanted = (model_id or DEFAULT_ID).strip()
    for spec in models():
        if spec.id == wanted:
            return spec
    raise Invalid(f"unknown model {wanted!r}", details={"available": [s.id for s in models()]})


def _metrics(registry_name: str, version: str) -> dict:
    try:
        return json.loads((registry_root() / registry_name / version / "metrics.json").read_text())
    except (OSError, ValueError):
        return {}


def _mean(tasks: dict, key: str) -> float | None:
    found = [v[key] for v in tasks.values() if isinstance(v, dict) and key in v]
    return round(sum(found) / len(found), 3) if found else None


def describe(spec: ModelSpec) -> dict:
    """What the Models page shows: whether it is ready, how many endpoints, and its held-out scores."""
    out: dict = {"id": spec.id, "name": spec.name, "description": spec.description, "beta": spec.beta, "default": spec.id == DEFAULT_ID, "variants": []}
    for variant in VARIANTS:
        registry_name = spec.registry(variant)
        version = production_version(registry_name) if registry_name else None
        if not version:
            continue
        metrics = _metrics(registry_name, version)
        split = "test" if metrics.get("test") else "val"
        tasks = metrics.get(split) or {}
        out["variants"].append({"variant": variant, "version": version, "split": split, "endpoints": len(tasks),
                                "mean_roc_auc": _mean(tasks, "roc_auc"), "mean_r2": _mean(tasks, "r2"),
                                "tasks": {k: {m: v[m] for m in ("roc_auc", "r2", "rmse", "n") if m in v} for k, v in tasks.items() if isinstance(v, dict)}})  # fmt: skip
    out["ready"] = bool(out["variants"])
    return out
