"""What the project already holds, summarised for the assistants: goal, where it stands, the team's keep/drop
calls with reasons, and recent results. Only ever the current project, read with the asking user's rights."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.core import Molecule, Project, ProjectMolecule
from app.services.workspace.journey import JourneyService
from app.services.workspace.results import ResultsService

MAX_DECISIONS, MAX_RESULTS = 25, 12


async def project_snapshot(db: AsyncSession, user_id: uuid.UUID, project_id: uuid.UUID) -> str:
    goal = (await db.execute(select(Project.goal).where(Project.id == project_id))).scalar_one_or_none()
    journey = await JourneyService(db).status(user_id, project_id)
    lines = [f"Goal: {goal}" if goal else "Goal: not written down yet."]
    lines.append("Path: " + ", ".join(f"{s['title']} ({s['count']})" for s in journey["steps"][1:]))
    rows = (await db.execute(
        select(ProjectMolecule, Molecule.canonical_smiles).join(Molecule, Molecule.id == ProjectMolecule.molecule_id)
        .where(ProjectMolecule.project_id == project_id, ProjectMolecule.decision.is_not(None), ProjectMolecule.deleted_at.is_(None))
        .order_by(ProjectMolecule.decided_at.desc()).limit(MAX_DECISIONS))).all()  # fmt: skip
    if rows:
        lines.append("Team decisions:")
        lines += [f"- {pm.decision}: {pm.label or smiles} [{smiles}]" + (f" because {pm.decision_reason}" if pm.decision_reason else "") for pm, smiles in rows]
    results = await ResultsService(db).list(user_id, project_id, limit=MAX_RESULTS)
    if results:
        lines.append("Recent results (id in brackets):")
        lines += [f"- {r['created_at'][:10]} {r['kind']} {r['title']}: {r['summary']} [{r['job_id'] or r['id']}]" for r in results]
    return "\n".join(lines)[:6000]
