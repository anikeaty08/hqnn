"""Where a project stands on the usual path: goal → add → check → shortlist → dock → make → decide.
It only suggests the next step; every tool works in any order."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_project
from app.models.core import Project, ProjectMolecule
from app.models.jobs import DockingRun, Job
from app.models.ml import PredictionRun

STEPS = (
    ("goal", "Set the goal", "Say what you are looking for; the assistant reads it."),
    ("add", "Add molecules", "Paste SMILES or names, upload a file, or generate new ones."),
    ("check", "Check them", "Predict safety, absorption and properties."),
    ("shortlist", "Shortlist", "Keep the promising ones."),
    ("dock", "Dock", "See how they fit your protein."),
    ("make", "Can it be made?", "Search for a synthesis route."),
    ("decide", "Decide", "Mark keep or drop, with the reason."),
)


def build_steps(counts: dict[str, int]) -> dict:
    """Pure: counts per step → the steps with done flags and the first one still open."""
    steps = [{"id": sid, "title": title, "hint": hint, "count": counts.get(sid, 0), "done": counts.get(sid, 0) > 0} for sid, title, hint in STEPS]
    return {"steps": steps, "next": next((s["id"] for s in steps if not s["done"]), None), "done": sum(s["done"] for s in steps), "total": len(steps)}


class JourneyService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _count(self, query) -> int:
        return (await self.db.execute(query)).scalar_one()

    async def status(self, user_id: uuid.UUID, project_id: uuid.UUID) -> dict:
        await require_project(self.db, user_id, project_id, "viewer")
        goal = (await self.db.execute(select(Project.goal).where(Project.id == project_id))).scalar_one()
        live = (ProjectMolecule.project_id == project_id, ProjectMolecule.deleted_at.is_(None))
        molecules = select(func.count()).select_from(ProjectMolecule).where(*live)
        return build_steps({
            "goal": 1 if goal else 0,
            "add": await self._count(molecules),
            "check": await self._count(select(func.count(func.distinct(PredictionRun.molecule_id))).where(PredictionRun.project_id == project_id)),
            "shortlist": await self._count(molecules.where((ProjectMolecule.stage.in_(("shortlisted", "docked", "lead"))) | (ProjectMolecule.decision == "keep"))),
            "dock": await self._count(select(func.count(func.distinct(DockingRun.molecule_id))).join(Job, Job.id == DockingRun.job_id)
                                      .where(Job.project_id == project_id, DockingRun.best_score.is_not(None))),
            "make": await self._count(select(func.count()).select_from(Job).where(Job.project_id == project_id, Job.kind == "retrosynthesis", Job.status == "succeeded")),
            "decide": await self._count(molecules.where(ProjectMolecule.decision.is_not(None))),
        })  # fmt: skip
