"""Loading inference engines (cached per process) and caching a molecule's prediction form."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from app.ml.errors import NoProductionModel
from app.ml.serving import catalog


class _NoRuntimeEngine:
    def predict(self, smiles: list[str]):
        raise NoProductionModel("the ML runtime is not installed in this image")


@lru_cache
def get_engine(registry_name: str = "hqnn"):
    """A production inference engine, loaded lazily (it raises NoProductionModel until a model has
    been promoted). The quantum model and its classical twin are separate registry entries."""
    spec = next((s for s in catalog.models() if registry_name in (s.quantum, s.classical)), catalog.STANDARD)
    try:
        return catalog.ENGINES[spec.engine](catalog.registry_root(), registry_name)
    except ImportError:  # lean API image without the `ml` extra: RDKit-computed values only
        return _NoRuntimeEngine()


@lru_cache(maxsize=16)
def pinned_engine(root: str, registry_name: str, version: str):
    """An engine fixed to one trained version, for testing a run before (or without) promoting it."""
    from app.ml.inference import InferenceEngine

    return InferenceEngine(Path(root), registry_name, pin=version)


def _encode_prediction(p) -> dict | None:
    if p is None:
        return None
    from dataclasses import asdict

    return asdict(p)


def _decode_prediction(d: dict | None):
    if d is None:
        return None
    from app.ml.inference import MoleculePrediction, TaskPrediction

    return MoleculePrediction(**{**d, "tasks": {k: TaskPrediction(**v) for k, v in d["tasks"].items()}})
