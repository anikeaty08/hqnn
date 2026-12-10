"""The project's activity log: every audited change to anything that belongs to it, newest first."""

from __future__ import annotations

import uuid

from sqlalchemy import and_, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_project
from app.models.ai import ProjectDocument
from app.models.core import Molecule, ProjectMolecule, Target, User
from app.models.jobs import ExperimentSweep, Job, TrainingRun
from app.models.support import AuditLog, Report, ShareLink
from app.services.workspace.activity_words import describe
from app.services.workspace.board import display_name

OWNED = {"project_molecule": ProjectMolecule, "job": Job, "training_run": TrainingRun, "target": Target, "project_document": ProjectDocument,
         "experiment_sweep": ExperimentSweep, "share_link": ShareLink, "report": Report}  # fmt: skip


class ActivityService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list(self, user_id: uuid.UUID, project_id: uuid.UUID, limit: int = 100) -> list[dict]:
        await require_project(self.db, user_id, project_id, "viewer")
        belongs = [AuditLog.entity_id == project_id]
        for entity_type, model in OWNED.items():
            ids = select(model.id).where(model.project_id == literal(project_id))
            belongs.append(and_(AuditLog.entity_type == entity_type, AuditLog.entity_id.in_(ids)))
        rows = list((await self.db.execute(
            select(AuditLog).where(or_(*belongs)).order_by(AuditLog.at.desc()).limit(max(1, min(limit, 500))))).scalars())  # fmt: skip

        actor_ids = {r.actor_id for r in rows if r.actor_id}
        names = {u.id: display_name(u) for u in (await self.db.execute(select(User).where(User.id.in_(actor_ids)))).scalars()} if actor_ids else {}
        pm_ids = {r.entity_id for r in rows if r.entity_type == "project_molecule"}
        molecules = {}
        if pm_ids:
            q = select(ProjectMolecule.id, ProjectMolecule.label, Molecule.canonical_smiles).join(Molecule, Molecule.id == ProjectMolecule.molecule_id)
            molecules = {pid: label or smiles[:40] for pid, label, smiles in (await self.db.execute(q.where(ProjectMolecule.id.in_(pm_ids)))).all()}
        return [{"at": r.at.isoformat(), "actor_id": str(r.actor_id) if r.actor_id else None, "actor_kind": r.actor_kind,
                 "by": "The assistant" if r.actor_kind == "agent" else names.get(r.actor_id, "The system"), "action": r.action, "entity_type": r.entity_type,
                 "text": describe(r.entity_type, r.action, r.before, r.after, molecules.get(r.entity_id)), "before": r.before, "after": r.after}
                for r in rows]  # fmt: skip
