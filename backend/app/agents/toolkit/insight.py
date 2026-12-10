"""Model insight: what the production models are, how well they did on held-out data, and how the
quantum model and its classical twin disagree on a molecule. Answers "how much should I trust this?"."""

from __future__ import annotations

from pathlib import Path

from rdkit import Chem

from app.agents.context import AppContext
from app.config import get_settings
from app.core.errors import Invalid
from app.ml.tasks import TASK_BY_KEY

MODELS = {"quantum": "hqnn", "classical": "hqnn-classical"}


def _registry():
    from app.ml.registry import Registry

    return Registry(Path(get_settings().local_storage_dir) / "models")


async def get_model_card(ctx: AppContext, property: str | None = None, model: str = "quantum") -> dict:  # noqa: A002
    """The production model behind predictions: version, training data, ensemble size, and its held-out
    (test split) metrics, overall or for one property."""
    if model not in MODELS:
        raise Invalid("model must be 'quantum' or 'classical'")
    reg = _registry()
    name = MODELS[model]
    version = reg.production_version(name)
    if version is None:
        return {"model": model, "available": False, "note": f"no production {model} model yet: predictions fall back to RDKit-computed values only"}
    card = reg.card(name, version)
    import json

    metrics = json.loads((reg.root / name / version / "metrics.json").read_text())
    test = metrics.get("test", {})
    if property is not None and property not in TASK_BY_KEY:
        raise Invalid(f"unknown property {property!r}; learned endpoints: {sorted(TASK_BY_KEY)}")
    if property:
        test = {property: test.get(property)}
    else:  # a summary: the mean of each metric family, plus the per-task numbers
        aucs = [m["roc_auc"] for m in metrics.get("test", {}).values() if m and "roc_auc" in m]
        r2s = [m["r2"] for m in metrics.get("test", {}).values() if m and "r2" in m]
        summary = {"mean_test_roc_auc": round(sum(aucs) / len(aucs), 3) if aucs else None, "mean_test_r2": round(sum(r2s) / len(r2s), 3) if r2s else None,
                   "tasks_scored": len(metrics.get("test", {}))}  # fmt: skip
    return {
        "model": model, "available": True, "name": name, "version": version, "status": card.status, "trained_at": card.created_at,
        "ensemble_members": card.n_members, "parameters": card.param_counts, "code_commit": card.code_commit,
        "training_labels": {property: card.task_label_counts.get(property)} if property else {"tasks": len(card.task_label_counts), "total_labels": sum(card.task_label_counts.values())},
        "split": "Bemis–Murcko scaffold split (test molecules have core structures the model never saw)",
        "test_metrics": {k: {m: round(v, 4) for m, v in (vals or {}).items()} for k, vals in test.items()},
        **({} if property else {"summary": summary}),
        "confidence_note": "each prediction carries a confidence from the spread of the ensemble members, and an applicability-domain flag when the molecule is unlike the training data",
    }  # fmt: skip


async def compare_quantum_classical(ctx: AppContext, smiles: str, properties: list[str] | None = None) -> dict:
    """The same molecule through the quantum model and its parameter-matched classical twin, side by side."""
    from app.core.db import session_scope
    from app.services.predictions import PredictionService

    mol = Chem.MolFromSmiles(smiles or "")
    if mol is None:
        raise Invalid(f"{smiles!r} is not a valid SMILES")
    canonical = Chem.MolToSmiles(mol)
    async with session_scope() as db:
        svc = PredictionService(db)
        q = await svc._predict_cached(canonical, "quantum")
        c = await svc._predict_cached(canonical, "classical")
    if q is None or c is None:
        missing = [n for n, p in (("quantum", q), ("classical", c)) if p is None]
        return {"smiles": canonical, "available": False, "note": f"no production {' or '.join(missing)} model yet"}
    keys = [k for k in (properties or sorted(q.tasks)) if k in q.tasks and k in c.tasks]
    rows = {k: {"quantum": round(q.tasks[k].value, 4), "classical": round(c.tasks[k].value, 4), "difference": round(q.tasks[k].value - c.tasks[k].value, 4),
                "quantum_confidence": q.tasks[k].confidence_label, "classical_confidence": c.tasks[k].confidence_label} for k in keys}  # fmt: skip
    return {"smiles": canonical, "available": True, "quantum_version": q.model_version, "classical_version": c.model_version,
            "in_domain": q.in_domain, "properties": rows,
            "note": "the twin swaps only the 8-qubit circuit for an MLP of about the same parameter count, so differences come from the circuit"}  # fmt: skip
