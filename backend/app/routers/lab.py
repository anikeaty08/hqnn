from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.config import get_settings
from app.core.deps import Db, User_
from app.core.errors import Invalid
from app.ml import circuit as circ
from app.ml.registry import Registry
from app.services.quantum import LabConfig, QuantumService

router = APIRouter(prefix="/quantum", tags=["quantum lab"])


class CircuitIn(BaseModel):
    feature_map: str = "angle"
    qubits: int = Field(default=8, ge=1, le=12)
    layers: int = Field(default=2, ge=1, le=16)
    entanglement: str = "ring"
    backend: str = "simulator"
    noise_p: float = Field(default=0.0, ge=0, le=1)


class RunIn(CircuitIn):
    project_id: uuid.UUID
    target_id: uuid.UUID | None = None
    property_key: str
    seed: int = 0
    epochs: int = Field(default=40, ge=1, le=300)
    members: int = Field(default=1, ge=1, le=5)
    train_fraction: float = Field(default=1.0, gt=0, le=1)
    shots: int = Field(default=100, ge=1, le=10000)
    device_arn: str | None = None
    focus: bool = True  # learn only this property (fast); False trains all of them, needed to promote
    name: str | None = Field(default=None, max_length=120)


class DescribeIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=4000)


class SweepIn(RunIn):
    varying_param: str
    values: list = Field(min_length=1, max_length=20)
    seeds: int = Field(default=3, ge=1, le=10)


class PromoteIn(BaseModel):
    override: bool = False


def _lab(b: RunIn) -> LabConfig:
    return LabConfig(b.property_key, b.feature_map, b.qubits, b.layers, b.entanglement, b.backend, b.noise_p,
                     b.seed, b.epochs, b.members, b.train_fraction, b.shots, b.device_arn, target_id=b.target_id, focus=b.focus, name=b.name)


@router.post("/preview")
async def preview(body: CircuitIn, user: User_) -> dict:
    """A rendered, read-only circuit diagram from the form's choices (not a circuit editor)."""
    try:
        return QuantumService.preview(circ.CircuitConfig(body.feature_map, body.qubits, body.layers, body.entanglement, body.backend, body.noise_p, device_arn="x" if body.backend == "real_hardware" else None))
    except ValueError as exc:
        raise Invalid(str(exc)) from exc


@router.post("/estimate")
async def estimate(body: RunIn, user: User_, db: Db) -> dict:
    return QuantumService(db).estimate(_lab(body))


@router.post("/runs", status_code=202)
async def start_run(body: RunIn, user: User_, db: Db) -> dict:
    """One 'Run experiment' trains the quantum model AND its classical baseline. Real hardware waits for approval."""
    run, job = await QuantumService(db).start(user.id, body.project_id, _lab(body))
    return {"run_id": str(run.id), "job_id": str(job.id), "status": job.status, "requires_approval": job.status == "awaiting_approval", "est_cents": job.est_cents}


@router.get("/runs")
async def list_runs(project_id: uuid.UUID, user: User_, db: Db, limit: int = Query(100, le=500)) -> list[dict]:
    return [{"id": str(r.id), "name": r.name, "status": status, "created_at": r.created_at.isoformat(), "job_id": str(r.job_id),
             "target_id": str(r.target_id) if r.target_id else None, "property": r.property_key, "backend": r.backend, "feature_map": r.feature_map,
             "qubits": r.qubits, "layers": r.layers, "sweep_id": str(r.sweep_id) if r.sweep_id else None, "focus": bool((r.settings or {}).get("focus")),
             "primary": ((r.metrics or {}).get("quantum") or {}).get("primary"), "classical_primary": ((r.metrics or {}).get("classical") or {}).get("primary"),
             "primary_metric": (r.metrics or {}).get("primary_metric"), "notes": r.notes, "promoted": r.promoted_model_id is not None}
            for r, status in await QuantumService(db).list_runs(user.id, project_id, limit)]  # fmt: skip


@router.patch("/runs/{run_id}")
async def describe_run(run_id: uuid.UUID, body: DescribeIn, user: User_, db: Db) -> dict:
    run = await QuantumService(db).describe(user.id, run_id, body.name, body.notes)
    return {"id": str(run.id), "name": run.name, "notes": run.notes}


@router.get("/sweeps")
async def list_sweeps(project_id: uuid.UUID, user: User_, db: Db) -> list[dict]:
    return await QuantumService(db).list_sweeps(user.id, project_id)


@router.get("/runs/{run_id}")
async def get_run(run_id: uuid.UUID, user: User_, db: Db) -> dict:
    return await QuantumService(db).get_run(user.id, run_id)


class ModelTestIn(BaseModel):
    smiles: str = Field(min_length=1, max_length=5000)


@router.post("/runs/{run_id}/test")
async def test_run(run_id: uuid.UUID, body: ModelTestIn, user: User_, db: Db) -> dict:
    """Try a trained model on a new molecule: the quantum model and its classical twin side by side."""
    return await QuantumService(db).test_model(user.id, run_id, body.smiles)


@router.post("/runs/{run_id}/approve", status_code=202)
async def approve(run_id: uuid.UUID, user: User_, db: Db) -> dict:
    """The explicit click that releases a real-hardware run; records who approved it."""
    run = await QuantumService(db).approve_hardware(user.id, run_id)
    return {"run_id": str(run.id), "approved_by": str(run.approved_by)}


@router.post("/runs/{run_id}/promote")
async def promote(run_id: uuid.UUID, body: PromoteIn, user: User_, db: Db) -> dict:
    """Promote only if the candidate beats production; otherwise the per-task table says why."""
    return await QuantumService(db).promote(user.id, run_id, body.override)


@router.post("/sweeps", status_code=202)
async def create_sweep(body: SweepIn, user: User_, db: Db) -> dict:
    return await QuantumService(db).create_sweep(user.id, body.project_id, _lab(body), body.varying_param, body.values, body.seeds)


@router.get("/sweeps/{sweep_id}")
async def sweep_results(sweep_id: uuid.UUID, user: User_, db: Db) -> dict:
    return await QuantumService(db).sweep_results(user.id, sweep_id)


@router.get("/models")
async def models(user: User_, name: str = "hqnn") -> dict:
    """Registry versions with status and validation metrics (every old prediction points at its version)."""
    s = get_settings()
    reg = Registry(Path(s.registry_dir or Path(s.local_storage_dir) / "models"))
    prod = reg.production_version(name)
    out = []
    for v in reversed(reg.versions(name)):
        try:
            card = reg.card(name, v)
        except Exception:  # noqa: BLE001
            continue
        out.append({"version": v, "status": card.status, "created_at": card.created_at, "n_members": card.n_members, "params": card.param_counts, "val_metrics": reg.metrics(name, v)})
    return {"name": name, "production": prod, "versions": out}
