"""The Results tab: everything the project has produced, by anyone in it, newest first. Each entry carries
the ids a screen needs to reopen it."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_project
from app.core.errors import Invalid
from app.jobs.runner import notification_text
from app.models.core import Molecule, ProjectMolecule, User
from app.models.jobs import ExperimentSweep, GenerationRun, Job, TrainingRun
from app.models.ml import PredictionRun, PredictionValue
from app.models.support import Report
from app.services.workspace.board import display_name
from app.services.report.view import prediction_entry
from app.services.report.verdict import verdict

KINDS = ("prediction", "screening", "generation", "docking", "route", "training", "sweep", "report")
JOB_KIND = {"batch_screen": "screening", "generation": "generation", "docking": "docking", "retrosynthesis": "route", "training": "training"}
TITLES = {"screening": "Batch screening", "generation": "Generated molecules", "docking": "Docking", "route": "Synthesis routes", "training": "Training run"}


class ResultsService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list(self, user_id: uuid.UUID, project_id: uuid.UUID, kind: str | None = None, limit: int = 100) -> list[dict]:
        await require_project(self.db, user_id, project_id, "viewer")
        if kind is not None and kind not in KINDS:
            raise Invalid(f"kind must be one of {KINDS}")
        limit = max(1, min(limit, 300))
        items: list[dict] = []
        if kind in (None, "prediction"):
            items += await self._predictions(project_id, limit)
        if kind is None or kind in JOB_KIND.values():
            items += await self._jobs(project_id, kind, limit)
        if kind in (None, "sweep"):
            items += await self._sweeps(project_id, limit)
        if kind in (None, "report"):
            items += await self._reports(project_id, limit)
        items.sort(key=lambda i: i["created_at"], reverse=True)
        items = items[:limit]
        names = await self._names({i["by_id"] for i in items if i["by_id"]})
        for item in items:
            by = item.pop("by_id")
            item["by"], item["mine"] = names.get(by), by == user_id
        return items

    async def _names(self, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not ids:
            return {}
        return {u.id: display_name(u) for u in (await self.db.execute(select(User).where(User.id.in_(ids)))).scalars()}

    async def _predictions(self, project_id: uuid.UUID, limit: int) -> list[dict]:
        """Single checks only; a screening's thousands of runs are one entry (the job)."""
        rows = (await self.db.execute(
            select(PredictionRun, Molecule.canonical_smiles, ProjectMolecule.label)
            .join(Molecule, Molecule.id == PredictionRun.molecule_id)
            .outerjoin(ProjectMolecule, (ProjectMolecule.molecule_id == PredictionRun.molecule_id) & (ProjectMolecule.project_id == project_id))
            .where(PredictionRun.project_id == project_id, PredictionRun.job_id.is_(None))
            .order_by(PredictionRun.created_at.desc()).limit(limit))).all()  # fmt: skip
        values: dict[uuid.UUID, dict] = {}
        if rows:
            q = select(PredictionValue).where(PredictionValue.run_id.in_([r.id for r, _, _ in rows]), PredictionValue.source == "model")
            for v in (await self.db.execute(q)).scalars():
                if v.value is not None:
                    values.setdefault(v.run_id, {})[v.property_key] = prediction_entry(v.property_key, v.value, v.confidence)
        out = []
        for run, smiles, label in rows:
            v = verdict(values.get(run.id, {}), run.in_domain, (run.config or {}).get("size"), None)
            out.append({"kind": "prediction", "id": str(run.id), "run_id": str(run.id), "job_id": None, "title": label or smiles, "smiles": smiles,
                        "summary": v["headline"] if v else "Computed properties only", "level": v["level"] if v else None, "status": "succeeded",
                        "created_at": run.created_at.isoformat(), "by_id": run.requested_by})  # fmt: skip
        return out

    async def _jobs(self, project_id: uuid.UUID, kind: str | None, limit: int) -> list[dict]:
        wanted = [k for k, shown in JOB_KIND.items() if kind in (None, shown)]
        jobs = list((await self.db.execute(
            select(Job).where(Job.project_id == project_id, Job.kind.in_(wanted)).order_by(Job.created_at.desc()).limit(limit))).scalars())  # fmt: skip
        jobs = [j for j in jobs if not (j.payload or {}).get("sweep_id")]  # a sweep's runs are listed under the sweep
        ids = [j.id for j in jobs]
        runs: dict[uuid.UUID, tuple[uuid.UUID, str | None]] = {}
        if ids:
            for jid, rid in (await self.db.execute(select(GenerationRun.job_id, GenerationRun.id).where(GenerationRun.job_id.in_(ids)))).all():
                runs[jid] = (rid, None)
            for jid, rid, name in (await self.db.execute(select(TrainingRun.job_id, TrainingRun.id, TrainingRun.name).where(TrainingRun.job_id.in_(ids)))).all():
                runs[jid] = (rid, name)
        out = []
        for j in jobs:
            shown = JOB_KIND[j.kind]
            run_id, name = runs.get(j.id, (None, None))
            summary = notification_text(j.kind, j.status, j.result or {}) if j.status in ("succeeded", "failed", "cancelled") else j.status.replace("_", " ").capitalize()
            out.append({"kind": shown, "id": str(j.id), "run_id": str(run_id) if run_id else None, "job_id": str(j.id), "title": name or TITLES[shown],
                        "summary": summary, "level": None, "status": j.status, "created_at": j.created_at.isoformat(), "by_id": j.owner_id})  # fmt: skip
        return out

    async def _sweeps(self, project_id: uuid.UUID, limit: int) -> list[dict]:
        rows = (await self.db.execute(
            select(ExperimentSweep).where(ExperimentSweep.project_id == project_id).order_by(ExperimentSweep.created_at.desc()).limit(limit))).scalars()  # fmt: skip
        return [{"kind": "sweep", "id": str(s.id), "run_id": str(s.id), "job_id": None, "title": s.name or f"Sweep over {s.varying_param}",
                 "summary": f"Varies {s.varying_param}, {s.seeds_per_point} seeds per point", "level": None, "status": "succeeded",
                 "created_at": s.created_at.isoformat(), "by_id": s.created_by} for s in rows]  # fmt: skip

    async def _reports(self, project_id: uuid.UUID, limit: int) -> list[dict]:
        rows = (await self.db.execute(
            select(Report).where(Report.project_id == project_id, Report.deleted_at.is_(None)).order_by(Report.created_at.desc()).limit(limit))).scalars()  # fmt: skip
        return [{"kind": "report", "id": str(r.id), "run_id": str(r.id), "job_id": None, "title": r.title, "summary": "PDF report", "level": None,
                 "status": "succeeded", "created_at": r.created_at.isoformat(), "by_id": r.created_by} for r in rows]  # fmt: skip
