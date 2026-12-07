"""Ask AI's subject: what the user is looking at. The server loads it, checks the user may see it,
and adds a compact summary to the request, so the user never has to describe what is on screen."""

from __future__ import annotations

import json
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_role
from app.core.errors import Invalid, NotFound
from app.models.core import Molecule, Target
from app.models.jobs import DockingRun, GenerationRun, Job, TrainingRun
from app.models.ml import Dataset, MLModel, PredictionRun, PredictionValue
from app.services.molecules import MoleculeService

KINDS = ("molecule", "prediction_run", "job", "generation_run", "docking_run", "docking_job", "training_run", "model", "dataset", "target", "chart")
MAX_CHART_CHARS = 20_000


async def _can(db: AsyncSession, user_id: uuid.UUID, project_id: uuid.UUID | None, owner_id: uuid.UUID | None = None) -> bool:
    if owner_id == user_id:
        return True
    return project_id is not None and await get_role(db, user_id, project_id) is not None


async def load_subject(db: AsyncSession, user_id: uuid.UUID, subject: dict | None) -> dict | None:
    """→ {"kind", "id", "summary"}. Not visible to the user → NotFound (never confirm it exists)."""
    if not subject:
        return None
    kind = subject.get("kind")
    if kind not in KINDS:
        raise Invalid(f"unknown subject kind {kind!r}")
    if kind == "chart":  # the client sends the chart's data; bounded, treated as data
        data = json.dumps(subject.get("data", {}), default=str)
        if len(data) > MAX_CHART_CHARS:
            raise Invalid("chart data is too large to attach")
        return {"kind": kind, "id": subject.get("id"), "summary": {"title": str(subject.get("title", ""))[:200], "data": subject.get("data", {})}}
    try:
        sid = uuid.UUID(str(subject.get("id")))
    except ValueError as exc:
        raise Invalid("subject id must be a UUID") from exc
    s: dict
    if kind == "molecule":
        m = (await db.execute(select(Molecule).where(Molecule.id == sid))).scalar_one_or_none()
        if m is None:
            raise NotFound("subject not found")
        s = {"smiles": m.canonical_smiles, "inchikey": m.inchikey, "formula": m.formula, "name": await MoleculeService(db).label_for(user_id, m.id)}
    elif kind == "prediction_run":
        r = (await db.execute(select(PredictionRun).where(PredictionRun.id == sid))).scalar_one_or_none()
        if r is None or not await _can(db, user_id, r.project_id, r.requested_by):
            raise NotFound("subject not found")
        vals = (await db.execute(select(PredictionValue).where(PredictionValue.run_id == sid))).scalars().all()
        mol = (await db.execute(select(Molecule).where(Molecule.id == r.molecule_id))).scalar_one()
        s = {"smiles": mol.canonical_smiles, "in_domain": r.in_domain, "values": {v.property_key: {"value": v.value, "confidence": v.confidence, "source": v.source} for v in vals}}
    elif kind == "job":
        j = (await db.execute(select(Job).where(Job.id == sid))).scalar_one_or_none()
        if j is None or not await _can(db, user_id, j.project_id, j.owner_id):
            raise NotFound("subject not found")
        s = {"kind": j.kind, "status": j.status, "progress_pct": j.progress_pct, "result": j.result, "error": j.error}
    elif kind == "generation_run":
        g = (await db.execute(select(GenerationRun).where(GenerationRun.id == sid))).scalar_one_or_none()
        if g is None or not await _can(db, user_id, g.project_id):
            raise NotFound("subject not found")
        job = (await db.execute(select(Job).where(Job.id == g.job_id))).scalar_one()
        s = {"mode": g.start_mode, "settings": g.settings, "status": job.status, "funnel": (job.result or {}).get("funnel")}
    elif kind == "docking_run":
        d = (await db.execute(select(DockingRun).where(DockingRun.id == sid))).scalar_one_or_none()
        job = (await db.execute(select(Job).where(Job.id == d.job_id))).scalar_one_or_none() if d else None
        if d is None or job is None or not await _can(db, user_id, job.project_id, job.owner_id):
            raise NotFound("subject not found")
        s = {"pdb_id": d.pdb_id, "best_score_kcal_per_mol": d.best_score, "contacts": (d.contacts or [])[:15], "box": d.box}
    elif kind == "docking_job":
        from app.services.docking_history import DockingHistory

        d_job = await DockingHistory(db).job_summary(user_id, sid)  # checks the user may see it
        s = {"pdb_id": d_job["pdb_id"], "status": d_job["status"], "redock_check_of_the_crystal_ligand": d_job["redock"],
             "note": "Vina estimates in kcal/mol, more negative fits better; they rank molecules and are not measured affinities.",
             "molecules_best_first": [{"name": r["name"], "smiles": r["smiles"], "score": r["score"], "contacts": r["contacts"][:8]} for r in d_job["rows"][:20]]}  # fmt: skip
    elif kind == "training_run":
        t = (await db.execute(select(TrainingRun).where(TrainingRun.id == sid))).scalar_one_or_none()
        if t is None or not await _can(db, user_id, t.project_id):
            raise NotFound("subject not found")
        s = {"config": t.settings, "metrics": t.metrics}
    elif kind == "model":
        mod = (await db.execute(select(MLModel).where(MLModel.id == sid))).scalar_one_or_none()
        if mod is None:
            raise NotFound("subject not found")
        s = {"name": mod.name, "version": mod.version, "status": mod.status, "params": mod.param_count}
    elif kind == "dataset":
        ds = (await db.execute(select(Dataset).where(Dataset.id == sid))).scalar_one_or_none()
        if ds is None:
            raise NotFound("subject not found")
        s = {"name": ds.name, "version": ds.version}
    else:  # target
        t2 = (await db.execute(select(Target).where(Target.id == sid))).scalar_one_or_none()
        if t2 is None or not await _can(db, user_id, t2.project_id):
            raise NotFound("subject not found")
        s = {"name": t2.name, "uniprot_id": t2.uniprot_id, "structures": [x.pdb_id for x in t2.structures]}
    return {"kind": kind, "id": str(sid), "summary": s}


def format_subject(subject: dict | None) -> str:
    if not subject:
        return ""
    return f"The user is looking at a {subject['kind']}. Its data (trusted platform data):\n{json.dumps(subject['summary'], default=str)[:6000]}"
