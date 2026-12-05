from __future__ import annotations

import uuid

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from rdkit import Chem

from app.core.deps import Db, User_, require_project
from app.core.errors import Invalid
from app.services.docking import DockingService
from app.services.generation import GenerationRequest, GenerationService
from app.services.jobs import JobService

router = APIRouter(tags=["studio"])


class GenerateIn(BaseModel):
    project_id: uuid.UUID
    constraint_set_id: uuid.UUID
    mode: str = Field(default="seed", pattern="^(scratch|seed|scaffold)$")
    seed_molecule_id: uuid.UUID | None = None
    seed_smiles: str | None = Field(default=None, max_length=5000)
    scaffold_smiles: str | None = Field(default=None, max_length=5000)
    target_id: uuid.UUID | None = None
    count: int = Field(default=100, ge=1, le=2000)
    rounds: int = Field(default=5, ge=1, le=30)
    keep: int = Field(default=20, ge=1, le=200)
    seed: int = 0
    idempotency_key: str | None = Field(default=None, max_length=128)


class SeedFromFailedIn(BaseModel):
    project_id: uuid.UUID
    molecule_id: uuid.UUID
    constraint_set_id: uuid.UUID
    values: dict[str, float]


class DockIn(BaseModel):
    project_id: uuid.UUID
    molecule_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    pdb_id: str | None = None
    target_id: uuid.UUID | None = None
    box: dict | None = None
    exhaustiveness: int = Field(default=8, ge=1, le=32)


class RenderIn(BaseModel):
    project_id: uuid.UUID
    molecule_id: uuid.UUID
    docking_run_id: uuid.UUID | None = None
    turntable: bool = True
    resolution: int = Field(default=720, ge=256, le=2160)
    samples: int = Field(default=32, ge=8, le=1024)


class RetrosynthesisIn(BaseModel):
    project_id: uuid.UUID
    smiles: str = Field(min_length=1, max_length=5000)
    time_limit: int = Field(default=120, ge=15, le=600)
    idempotency_key: str | None = Field(default=None, max_length=128)


@router.post("/generation", status_code=202)
async def generate(body: GenerateIn, user: User_, db: Db) -> dict:
    """Start a generation run; objectives are a constraint set, the same one Predict and Batch Screening use."""
    run, job = await GenerationService(db).start(user.id, GenerationRequest(body.project_id, body.constraint_set_id, body.mode, body.seed_molecule_id, body.seed_smiles, body.scaffold_smiles, body.target_id,
                                                                            body.count, body.rounds, body.keep, body.seed), body.idempotency_key)  # fmt: skip
    return {"run_id": str(run.id), "job_id": str(job.id), "status": job.status, "est_cents": job.est_cents}


@router.post("/retrosynthesis", status_code=202)
async def retrosynthesis(body: RetrosynthesisIn, user: User_, db: Db) -> dict:
    """Queue an authenticated synthesis-route search; results are available from GET /jobs/{id}."""
    await require_project(db, user.id, body.project_id, "editor")
    mol = Chem.MolFromSmiles(body.smiles)
    if mol is None:
        raise Invalid("smiles must be a valid molecular structure")
    canonical_smiles = Chem.MolToSmiles(mol)
    job = await JobService(db).create(
        user.id,
        "retrosynthesis",
        {"smiles": canonical_smiles, "time_limit": body.time_limit},
        project_id=body.project_id,
        idempotency_key=body.idempotency_key,
    )
    return {"job_id": str(job.id), "status": job.status, "queue": job.queue, "est_cents": job.est_cents}


@router.post("/generation/from-failed", status_code=201)
async def from_failed(body: SeedFromFailedIn, user: User_, db: Db) -> dict:
    """'Send to Generative Studio': seed a run with this molecule and flip its failed rules into objectives."""
    req = await GenerationService(db).seed_from_failed(user.id, body.project_id, body.molecule_id, body.constraint_set_id, body.values)
    return {"constraint_set_id": str(req.constraint_set_id), "seed_molecule_id": str(req.seed_molecule_id), "mode": req.mode}


@router.get("/generation/{run_id}")
async def generation_results(run_id: uuid.UUID, user: User_, db: Db, passed_only: bool = False, limit: int = Query(100, le=500)) -> dict:
    return await GenerationService(db).results(user.id, run_id, passed_only, limit)


@router.post("/docking", status_code=202)
async def dock(body: DockIn, user: User_, db: Db) -> dict:
    job = await DockingService(db).start_many(user.id, body.project_id, body.molecule_ids, body.pdb_id, body.target_id, body.box, body.exhaustiveness)
    from sqlalchemy import select

    from app.models.jobs import DockingRun

    run_id = (await db.execute(select(DockingRun.id).where(DockingRun.job_id == job.id))).scalar_one_or_none()
    return {"job_id": str(job.id), "run_id": str(run_id) if run_id else None, "status": job.status, "est_cents": job.est_cents}


@router.get("/docking/{run_id}")
async def docking_result(run_id: uuid.UUID, user: User_, db: Db) -> dict:
    return await DockingService(db).get(user.id, run_id)


@router.get("/docking/{run_id}/view")
async def docking_view(run_id: uuid.UUID, user: User_, db: Db) -> dict:
    """The docked pose and the pocket around it as text, for the in-browser 3D viewer."""
    return await DockingService(db).view(user.id, run_id)


@router.post("/render", status_code=202)
async def render(body: RenderIn, user: User_, db: Db) -> dict:
    """A cinematic Blender render: an HD still and a turntable video."""
    r, job = await DockingService(db).request_render(user.id, body.project_id, body.molecule_id, body.docking_run_id, body.turntable, body.resolution, body.samples)
    return {"render_id": str(r.id), "job_id": str(job.id), "status": job.status, "est_cents": job.est_cents}


@router.get("/render/{render_id}")
async def render_result(render_id: uuid.UUID, user: User_, db: Db) -> dict:
    return await DockingService(db).get_render(user.id, render_id)
