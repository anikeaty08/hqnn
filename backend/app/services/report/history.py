"""Reopening a stored prediction, and saving a quick check into a project afterwards.

Stored runs are append-only evidence, so "save to project" writes a copy that carries the same numbers."""

from __future__ import annotations

import uuid

from rdkit import Chem
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chem import constraints as cons
from app.chem import descriptors, similarity
from app.core import keypolicy
from app.core.deps import get_role, require_project
from app.core.errors import NotFound
from app.ml.serving import catalog
from app.models.ml import MLModel, PredictionRun, PredictionValue
from app.services.constraints import ConstraintService
from app.services.molecules import MoleculeService
from app.services.predictions import PredictionService, Report
from app.services.report.view import prediction_entry
from app.services.report.verdict import sections, verdict


class PredictionHistory:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _visible_run(self, user_id: uuid.UUID, run_id: uuid.UUID) -> PredictionRun:
        """Yours, or made in a project you belong to. Anything else looks like it does not exist."""
        run = (await self.db.execute(select(PredictionRun).where(PredictionRun.id == run_id))).scalar_one_or_none()
        if run is not None:
            if run.project_id is not None:
                if await get_role(self.db, user_id, run.project_id) is not None:
                    return run
            elif run.requested_by == user_id and keypolicy.bound_project.get() is None:
                return run
        raise NotFound("run not found")

    async def _values(self, run_id: uuid.UUID) -> list[PredictionValue]:
        return list((await self.db.execute(select(PredictionValue).where(PredictionValue.run_id == run_id))).scalars())

    async def reopen(self, user_id: uuid.UUID, run_id: uuid.UUID) -> Report:
        run = await self._visible_run(user_id, run_id)
        mol_row = await MoleculeService(self.db).get(run.molecule_id)
        computed = descriptors.compute(Chem.MolFromSmiles(mol_row.canonical_smiles))
        config = run.config or {}
        stored = await self._values(run.id)
        predictions = {v.property_key: prediction_entry(v.property_key, v.value, v.confidence)
                       for v in stored if v.source == "model" and v.value is not None}  # fmt: skip

        constraints_out = None
        if run.constraint_set_id:
            rules = await ConstraintService(self.db).rules_of(run.constraint_set_id)
            ev = cons.evaluate(rules, {v.property_key: v.value for v in stored})
            constraints_out = {
                "passed_hard": ev.passed_hard, "soft_score": ev.soft_score, "explanation": ev.explain(),
                "results": [{"property": r.rule.property_key, "kind": r.rule.kind, "limit": r.rule.limit_text(), "actual": r.actual,
                             "passed": r.passed, "satisfaction": r.satisfaction} for r in ev.results],
            }  # fmt: skip

        model = (await self.db.get(MLModel, run.model_id)) if run.model_id else None
        report = Report(
            molecule_id=mol_row.id, smiles=mol_row.canonical_smiles, inchikey=mol_row.inchikey, run_id=run.id,
            model_version=model.version if model else None, computed=computed, predictions=predictions,
            evidence={"experimental": await PredictionService(self.db).experimental(mol_row.id)}, constraints=constraints_out,
            similar_drugs=[{"name": n.name, "smiles": n.smiles, "similarity": round(n.similarity, 3)} for n in similarity.nearest(mol_row.canonical_smiles, 5)],
            warnings=list(config.get("warnings") or []), model_id=config.get("model_id") or "standard",
            model_name=next((s.name for s in catalog.models() if s.id == (config.get("model_id") or "standard")), "Retired model"),
        )  # fmt: skip
        report.sections = sections(predictions)
        report.verdict = verdict(predictions, run.in_domain, config.get("size"), constraints_out)
        return report

    async def save_to_project(self, user_id: uuid.UUID, run_id: uuid.UUID, project_id: uuid.UUID, label: str | None = None) -> uuid.UUID:
        run = await self._visible_run(user_id, run_id)
        await require_project(self.db, user_id, project_id, "editor")
        if run.project_id == project_id:
            await MoleculeService(self.db).add_to_project(project_id, run.molecule_id, user_id, label=label)
            return run.id
        copy = PredictionRun(molecule_id=run.molecule_id, model_id=run.model_id, requested_by=user_id, project_id=project_id,
                             constraint_set_id=None, in_domain=run.in_domain, config={**(run.config or {}), "copied_from": str(run.id)})  # fmt: skip
        self.db.add(copy)
        await self.db.flush()
        for v in await self._values(run.id):
            self.db.add(PredictionValue(run_id=copy.id, property_key=v.property_key, value=v.value, confidence=v.confidence, source=v.source))
        molecules = MoleculeService(self.db)
        await molecules.add_to_project(project_id, run.molecule_id, user_id, label=label)
        await molecules.advance_if_earlier(project_id, run.molecule_id, "screened")
        return copy.id
