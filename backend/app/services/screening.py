"""Batch screening: validated molecules → predictions + constraint evaluation, in chunks.

The same constraint sets as Predict apply, and a set can be re-applied to an already-screened batch
with different thresholds without re-running predictions (`reapply`)."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass

from rdkit import Chem
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chem import constraints as cons
from app.chem import descriptors
from app.core.deps import require_project
from app.ml.serving import catalog
from app.core.errors import NotFound
from app.ml.tasks import TASK_BY_KEY
from app.models.core import Project, ProjectMolecule
from app.models.ml import PredictionRun, PredictionValue
from app.services.constraints import ConstraintService
from app.services.molecules import MoleculeService


@dataclass(slots=True)
class ScreenedRow:
    molecule_id: uuid.UUID
    smiles: str
    values: dict[str, float]
    passed_hard: bool | None
    soft_score: float | None
    in_domain: bool | None
    failed_rules: list[str]


class ScreeningService:
    def __init__(self, db: AsyncSession, engine=None):
        self.db = db
        self.engine = engine

    async def screen_chunk(self, user_id: uuid.UUID, project_id: uuid.UUID, smiles: list[str], names: list[str | None],
                           constraint_set_id: uuid.UUID | None, job_id: uuid.UUID | None) -> list[ScreenedRow]:  # fmt: skip
        """Predict a chunk in one batched model call, then store runs, values and evaluations."""
        from app.ml.errors import NoProductionModel
        from app.services.predictions import PredictionService, get_engine

        mols = MoleculeService(self.db)
        rows = [await mols.get_or_create(s) for s in smiles]
        labels = dict(zip((r.id for r in rows), names, strict=True))
        spec = catalog.require_model((await self.db.execute(select(Project.default_model).where(Project.id == project_id))).scalar_one_or_none())
        eng = self.engine or get_engine(spec.quantum)
        try:
            preds = await asyncio.to_thread(eng.predict, [r.canonical_smiles for r in rows])  # off the event loop
        except NoProductionModel:
            preds = [None] * len(rows)
        ps = PredictionService(self.db, engine=self.engine)
        rules = await ConstraintService(self.db).rules_of(constraint_set_id) if constraint_set_id else []
        out: list[ScreenedRow] = []
        for row, pred in zip(rows, preds, strict=True):
            computed = descriptors.compute(Chem.MolFromSmiles(row.canonical_smiles))["values"]
            run = PredictionRun(molecule_id=row.id, requested_by=user_id, project_id=project_id, job_id=job_id, constraint_set_id=constraint_set_id,
                                in_domain=pred.in_domain if pred else None, config={"batch": True, "model_id": spec.id, "size": getattr(pred, "size", None)})  # fmt: skip
            self.db.add(run)
            await self.db.flush()
            await ps._ensure_properties({**{k: None for k in computed}, **({k: None for k in pred.tasks} if pred else {})})
            values: dict[str, float] = dict(computed)
            for k, v in computed.items():
                self.db.add(PredictionValue(run_id=run.id, property_key=k, value=v, confidence=1.0, source="rdkit"))
            if pred:
                for k, tp in pred.tasks.items():
                    values[k] = tp.value
                    self.db.add(PredictionValue(run_id=run.id, property_key=k, value=tp.value, confidence=tp.confidence, source="model"))
            passed = soft = None
            failed: list[str] = []
            if constraint_set_id:
                _, ev = await ConstraintService(self.db).evaluate_and_store(constraint_set_id, row.id, run.id, values)
                passed, soft, failed = ev.passed_hard, ev.soft_score, [r.rule.property_key for r in ev.results if not r.passed and r.rule.kind == "hard"]
            await mols.add_to_project(project_id, row.id, user_id, label=labels.get(row.id))
            await mols.advance_if_earlier(project_id, row.id, "screened")
            out.append(ScreenedRow(row.id, row.canonical_smiles, values, passed, soft, pred.in_domain if pred else None, failed))
        _ = rules
        return out

    async def reapply(self, user_id: uuid.UUID, project_id: uuid.UUID, set_id: uuid.UUID, job_id: uuid.UUID | None = None, limit: int = 5000) -> list[dict]:
        """Re-evaluate a (possibly tighter) constraint set over the *latest stored predictions* of the
        project's molecules — no model call. Returns rows ranked hard-pass first, then soft score."""
        await require_project(self.db, user_id, project_id, "viewer")
        rules = await ConstraintService(self.db).get(user_id, set_id)
        rule_objs = await ConstraintService(self.db).rules_of(rules.id)
        pms = (await self.db.execute(select(ProjectMolecule).where(ProjectMolecule.project_id == project_id, ProjectMolecule.deleted_at.is_(None)).limit(limit))).scalars().all()
        if not pms:
            raise NotFound("no molecules in this project")
        results = []
        for pm in pms:
            run = (await self.db.execute(
                select(PredictionRun)
                .where(PredictionRun.molecule_id == pm.molecule_id, PredictionRun.project_id == project_id)
                .order_by(PredictionRun.created_at.desc())
                .limit(1)
            )).scalar_one_or_none()
            if run is None:
                continue
            vals = {v.property_key: v.value for v in (await self.db.execute(select(PredictionValue).where(PredictionValue.run_id == run.id))).scalars()}
            ev = cons.evaluate(rule_objs, vals)
            results.append({"molecule_id": str(pm.molecule_id), "stage": pm.stage, "passed_hard": ev.passed_hard, "soft_score": ev.soft_score,
                            "why": ev.explain() if not ev.passed_hard else None})  # fmt: skip
        results.sort(key=lambda r: (r["passed_hard"], r["soft_score"] or 0.0), reverse=True)
        return results


_ = TASK_BY_KEY
