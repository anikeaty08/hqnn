"""The project board: each molecule with what is known about it here (where it came from, how it was
checked, its best docking score) and the team's keep/drop call with the reason."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_project
from app.core.errors import Invalid, NotFound
from app.models.base import utcnow
from app.models.core import STAGES, Molecule, ProjectMolecule, User
from app.models.jobs import DockingRun, GenerationCandidate, GenerationRun, Job
from app.models.ml import PredictionRun
from app.services import audit

DECISIONS = ("keep", "drop")


def display_name(user: User | None) -> str | None:
    return (user.display_name or user.email) if user else None


class BoardService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def board(self, user_id: uuid.UUID, project_id: uuid.UUID) -> dict:
        await require_project(self.db, user_id, project_id, "viewer")
        rows = (await self.db.execute(
            select(ProjectMolecule, Molecule, User)
            .join(Molecule, Molecule.id == ProjectMolecule.molecule_id)
            .outerjoin(User, User.id == ProjectMolecule.decided_by)
            .where(ProjectMolecule.project_id == project_id, ProjectMolecule.deleted_at.is_(None))
            .order_by(ProjectMolecule.added_at.desc()))).all()  # fmt: skip
        checks = dict((await self.db.execute(
            select(PredictionRun.molecule_id, func.count()).where(PredictionRun.project_id == project_id).group_by(PredictionRun.molecule_id))).all())  # fmt: skip
        docked = dict((await self.db.execute(
            select(DockingRun.molecule_id, func.min(DockingRun.best_score)).join(Job, Job.id == DockingRun.job_id)
            .where(Job.project_id == project_id).group_by(DockingRun.molecule_id))).all())  # fmt: skip
        generated = set((await self.db.execute(
            select(GenerationCandidate.molecule_id).join(GenerationRun, GenerationRun.id == GenerationCandidate.run_id)
            .where(GenerationRun.project_id == project_id))).scalars())  # fmt: skip

        columns: dict[str, list] = {s: [] for s in STAGES}
        for pm, mol, decider in rows:
            columns[pm.stage].append({
                "molecule_id": str(mol.id), "smiles": mol.canonical_smiles, "label": pm.label, "name": pm.label, "notes": pm.notes,
                "origin": "generated" if mol.id in generated else "added", "checks": checks.get(mol.id, 0), "best_docking": docked.get(mol.id),
                "decision": pm.decision, "decision_reason": pm.decision_reason, "decided_by": display_name(decider) if pm.decision else None,
                "decided_at": pm.decided_at.isoformat() if pm.decided_at else None,
            })  # fmt: skip
        return {"stages": list(STAGES), "columns": columns}

    async def decide(self, user_id: uuid.UUID, project_id: uuid.UUID, molecule_id: uuid.UUID, decision: str | None, reason: str | None) -> ProjectMolecule:
        await require_project(self.db, user_id, project_id, "editor")
        if decision is not None and decision not in DECISIONS:
            raise Invalid("decision must be keep, drop or null")
        reason = (reason or "").strip()[:2000] or None
        if decision == "drop" and not reason:
            raise Invalid("say why you are dropping it, so the team (and the assistant) can answer that later")
        pm = (await self.db.execute(select(ProjectMolecule).where(
            ProjectMolecule.project_id == project_id, ProjectMolecule.molecule_id == molecule_id, ProjectMolecule.deleted_at.is_(None)))).scalar_one_or_none()  # fmt: skip
        if pm is None:
            raise NotFound("molecule is not in this project")
        before = {"decision": pm.decision, "reason": pm.decision_reason}
        pm.decision, pm.decision_reason = decision, reason if decision else None
        pm.decided_by, pm.decided_at = (user_id, utcnow()) if decision else (None, None)
        await audit.record(self.db, user_id, "project_molecule", pm.id, "decision", before=before, after={"decision": decision, "reason": reason})
        return pm
