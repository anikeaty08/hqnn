"""Single experiments: preview, cost, start, approve, read, name."""

from __future__ import annotations

import uuid
from dataclasses import asdict

from sqlalchemy import func, select

from app.clients import braket
from app.core.deps import require_project
from app.core.errors import Conflict, NotFound
from app.ml import circuit as circ
from app.models.base import utcnow
from app.models.core import Target
from app.models.jobs import Job, TrainingRun
from app.realtime.events import emit
from app.services import audit
from app.services.jobs import JobService
from app.services.quantum.config import HARDWARE_MAX_SAMPLES, LabConfig
from app.services.quantum.verdict import run_verdict


class RunsMixin:
    @staticmethod
    def preview(cfg: circ.CircuitConfig) -> dict:
        """Read-only circuit diagram + gate/depth/parameter counts for the preview step."""
        return {"svg": circ.draw_circuit_svg(cfg), "stats": circ.circuit_stats(cfg), "config": cfg.to_dict()}

    def estimate(self, cfg: LabConfig) -> dict:
        """What the confirmation dialog shows. Real hardware gets a dollar/queue estimate."""
        cfg.validate()
        c = cfg.circuit()
        out = {"backend": cfg.backend, "requires_approval": cfg.backend == "real_hardware", "circuit": circ.circuit_stats(c)}
        if cfg.backend == "real_hardware":
            out["hardware"] = braket.estimate(cfg.device_arn or braket.DEFAULT_DEVICE, HARDWARE_MAX_SAMPLES, c.n_params, cfg.epochs, cfg.shots).as_dict()
        return out

    async def start(self, user_id: uuid.UUID, project_id: uuid.UUID, cfg: LabConfig, sweep: tuple[uuid.UUID, int] | None = None) -> tuple[TrainingRun, Job]:
        await require_project(self.db, user_id, project_id, "editor")
        cfg.validate()
        if cfg.target_id is not None:
            target = (await self.db.execute(select(Target.id).where(Target.id == cfg.target_id, Target.project_id == project_id))).scalar_one_or_none()
            if target is None:
                raise NotFound("target not found")
        settings = asdict(cfg)
        if cfg.target_id is not None:
            settings["target_id"] = str(cfg.target_id)
        payload = {"lab": settings, **({"sweep_id": str(sweep[0])} if sweep else {})}
        hardware = cfg.backend == "real_hardware"
        if hardware:
            cfg.device_arn = cfg.device_arn or braket.DEFAULT_DEVICE
            payload["lab"]["device_arn"] = cfg.device_arn
            payload["backend"], payload["shots"] = "real_hardware", cfg.shots
        job = await JobService(self.db).create(user_id, "training", payload, project_id=project_id, defer_send=hardware)
        run = TrainingRun(job_id=job.id, project_id=project_id, target_id=cfg.target_id, property_key=cfg.property_key, feature_map=cfg.feature_map, qubits=cfg.qubits,
                          layers=cfg.layers, entanglement=cfg.entanglement, backend=cfg.backend, seed=cfg.seed, settings=settings,
                          sweep_id=sweep[0] if sweep else None, sweep_point_index=sweep[1] if sweep else None, name=(cfg.name or "").strip()[:120] or None)  # fmt: skip
        self.db.add(run)
        if hardware:  # same costed-action pattern as Discovery's gates: estimate, explicit click, who approved
            job.status = "awaiting_approval"
            job.est_cents = self.estimate(cfg)["hardware"]["est_cents"]
            await emit(self.db, user_id, "agent.approval_needed", {"kind": "quantum_hardware", "job_id": str(job.id), "est": self.estimate(cfg)["hardware"]}, job.id)
        await self.db.flush()
        return run, job

    async def approve_hardware(self, user_id: uuid.UUID, run_id: uuid.UUID) -> TrainingRun:
        run = await self._run(user_id, run_id, "editor")
        job = (await self.db.execute(select(Job).where(Job.id == run.job_id))).scalar_one()
        if job.status != "awaiting_approval":
            raise Conflict("this run is not waiting for approval")
        run.approved_by, run.approved_at = user_id, utcnow()
        job.status = "queued"
        await audit.record(self.db, user_id, "training_run", run.id, "approve_hardware", after={"est_cents": job.est_cents})
        await JobService(self.db).enqueue_after_commit(job)
        return run

    async def _run(self, user_id: uuid.UUID, run_id: uuid.UUID, min_role: str = "viewer") -> TrainingRun:
        run = (await self.db.execute(select(TrainingRun).where(TrainingRun.id == run_id))).scalar_one_or_none()
        if run is None:
            raise NotFound("run not found")
        await require_project(self.db, user_id, run.project_id, min_role)
        return run

    async def get_run(self, user_id: uuid.UUID, run_id: uuid.UUID) -> dict:
        run = await self._run(user_id, run_id)
        job = (await self.db.execute(select(Job).where(Job.id == run.job_id))).scalar_one()
        ahead = None
        if job.status == "queued":  # a count only: heavy jobs run one at a time
            ahead = (await self.db.execute(select(func.count()).select_from(Job).where(
                Job.queue == job.queue, Job.status.in_(("queued", "running")), Job.created_at < job.created_at))).scalar_one()
        return {"name": run.name, "notes": run.notes, "verdict": run_verdict(run.metrics), "queue_ahead": ahead, "created_at": run.created_at.isoformat(),
                "id": str(run.id), "job_id": str(job.id), "target_id": str(run.target_id) if run.target_id else None,
                "status": job.status, "progress_pct": job.progress_pct, "config": run.settings,
                "metrics": run.metrics, "sweep_id": str(run.sweep_id) if run.sweep_id else None, "promoted_model_id": str(run.promoted_model_id) if run.promoted_model_id else None,
                "approved_by": str(run.approved_by) if run.approved_by else None, "error": job.error}  # fmt: skip

    async def list_runs(self, user_id: uuid.UUID, project_id: uuid.UUID, limit: int = 100) -> list[tuple[TrainingRun, str]]:
        """Newest first, each with its job's status."""
        await require_project(self.db, user_id, project_id, "viewer")
        q = (select(TrainingRun, Job.status).join(Job, Job.id == TrainingRun.job_id).where(TrainingRun.project_id == project_id)
             .order_by(TrainingRun.created_at.desc()).limit(min(limit, 500)))
        return [(run, status) for run, status in (await self.db.execute(q)).all()]

    async def describe(self, user_id: uuid.UUID, run_id: uuid.UUID, name: str | None, notes: str | None) -> TrainingRun:
        """Change a run's name or notes; None leaves that one as it is, an empty string clears it."""
        run = await self._run(user_id, run_id, "editor")
        changed = {}
        if name is not None:
            run.name = changed["name"] = name.strip()[:120] or None
        if notes is not None:
            run.notes = changed["notes"] = notes.strip()[:4000] or None
        if changed:
            await audit.record(self.db, user_id, "training_run", run.id, "update", after=changed)
        return run
