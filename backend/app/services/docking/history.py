"""Reading docking jobs back: a project's past jobs, and one job as a ranked table."""

from __future__ import annotations

import json
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.storage import Storage, get_storage
from app.core.deps import require_project
from app.core.errors import NotFound
from app.models.core import Molecule, ProjectMolecule
from app.models.jobs import DockingRun, Job


class DockingHistory:
    def __init__(self, db: AsyncSession, storage: Storage | None = None):
        self.db, self.storage = db, storage or get_storage()

    async def history(self, user_id: uuid.UUID, project_id: uuid.UUID, limit: int = 30) -> list[dict]:
        """Past docking jobs of a project, newest first, so any of them can be reopened."""
        await require_project(self.db, user_id, project_id, "viewer")
        jobs = (await self.db.execute(select(Job).where(Job.project_id == project_id, Job.kind == "docking")
                                      .order_by(Job.created_at.desc()).limit(limit))).scalars().all()  # fmt: skip
        runs = (await self.db.execute(select(DockingRun).where(DockingRun.job_id.in_([j.id for j in jobs])))).scalars().all() if jobs else []
        out = []
        for j in jobs:
            scores = [r.best_score for r in runs if r.job_id == j.id and r.best_score is not None]
            out.append({"job_id": str(j.id), "created_at": j.created_at.isoformat(), "status": j.status, "pdb_id": j.payload.get("pdb_id"),
                        "n_molecules": len(j.payload.get("molecule_ids", [])), "best_score": min(scores, default=None)})  # fmt: skip
        return out

    async def job_summary(self, user_id: uuid.UUID, job_id: uuid.UUID) -> dict:
        """One docking job as a whole: every molecule ranked best first, progress, queue position and the redock check."""
        job = (await self.db.execute(select(Job).where(Job.id == job_id, Job.kind == "docking"))).scalar_one_or_none()
        if job is None or job.project_id is None:
            raise NotFound("docking job not found")
        await require_project(self.db, user_id, job.project_id, "viewer")
        ids = [uuid.UUID(m) for m in job.payload.get("molecule_ids", [])]
        mols = {m.id: m for m in (await self.db.execute(select(Molecule).where(Molecule.id.in_(ids)))).scalars()}
        labels = dict((await self.db.execute(select(ProjectMolecule.molecule_id, ProjectMolecule.label)
                                             .where(ProjectMolecule.project_id == job.project_id, ProjectMolecule.molecule_id.in_(ids)))).all())  # fmt: skip
        runs = {r.molecule_id: r for r in (await self.db.execute(select(DockingRun).where(DockingRun.job_id == job.id))).scalars()}
        rows = []
        for mid in ids:
            m, r = mols.get(mid), runs.get(mid)
            done = r is not None and r.best_score is not None
            rows.append({"molecule_id": str(mid), "name": labels.get(mid), "smiles": m.canonical_smiles if m else None,
                         "run_id": str(r.id) if done else None, "score": r.best_score if done else None,
                         "contacts": [c.get("residue") for c in (r.contacts or []) if c.get("residue")] if done else []})  # fmt: skip
        rows.sort(key=lambda x: (x["score"] is None, x["score"] or 0.0))
        ahead = None
        if job.status == "queued":  # a count only: heavy jobs run one at a time
            ahead = (await self.db.execute(select(func.count()).select_from(Job).where(
                Job.queue == job.queue, Job.status.in_(["queued", "running"]), Job.created_at < job.created_at))).scalar_one()  # fmt: skip
        redock = None
        try:
            redock = json.loads(await self.storage.get(f"docking/{job.id}/redock.json"))
        except Exception:  # noqa: BLE001 - not written yet, or a structure without a usable ligand
            redock = None
        return {"job_id": str(job.id), "status": job.status, "pdb_id": job.payload.get("pdb_id"), "created_at": job.created_at.isoformat(),
                "total": len(ids), "docked": sum(1 for x in rows if x["score"] is not None), "queue_ahead": ahead, "redock": redock, "rows": rows}  # fmt: skip
