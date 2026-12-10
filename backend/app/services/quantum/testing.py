"""Trying a trained model on a new molecule."""

from __future__ import annotations

import uuid

from app.chem.limits import MAX_SMILES_CHARS
from app.core.errors import Conflict, Invalid


class TestingMixin:
    async def test_model(self, user_id: uuid.UUID, run_id: uuid.UUID, smiles: str) -> dict:
        """Run this trained model, and its classical twin, on one new molecule. Any member of the project can do it."""
        import asyncio
        from pathlib import Path

        from app.clients.storage import get_storage
        from app.config import get_settings
        from app.ml.model_store import ensure_version
        from app.services.predictions import pinned_engine

        run = await self._run(user_id, run_id, "viewer")
        m = run.metrics or {}
        smiles = (smiles or "").strip()
        if not smiles or len(smiles) > MAX_SMILES_CHARS:
            raise Invalid(f"give one SMILES of up to {MAX_SMILES_CHARS} characters")
        if not m.get("registry_version"):
            raise Conflict("this run has no trained model yet (it may still be running)")
        s = get_settings()
        root = Path(s.registry_dir or Path(s.local_storage_dir) / "models")
        out: dict = {}
        for label, name, version in (("quantum", "hqnn", m["registry_version"]), ("classical", "hqnn-classical", m.get("classical_registry_version"))):
            if not version:
                continue
            await ensure_version(get_storage(), root, name, version)
            pred = (await asyncio.to_thread(pinned_engine(str(root), name, version).predict, [smiles]))[0]
            if not pred.inchikey:
                raise Invalid(f"this structure cannot be scored: {'; '.join(pred.warnings) or 'rejected'}")
            t = pred.tasks.get(run.property_key)
            out[label] = {"version": version, "value": t.value if t else None, "confidence": t.confidence if t else None,
                          "confidence_label": t.confidence_label if t else None, "in_domain": pred.in_domain,
                          "max_similarity": pred.max_similarity, "warnings": pred.warnings}  # fmt: skip
        return {"run_id": str(run.id), "property": run.property_key, "smiles": smiles, "models": out}
