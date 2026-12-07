"""Quantum Lab (docs/design/quantum-lab.md): circuit preview, training runs, sweeps, promotion.

One "Run experiment" trains the quantum model *and* its classical twin; a real-hardware run waits at
the same approval gate Discovery uses; a sweep fans out into one run per point per seed."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import braket
from app.core.deps import require_project
from app.core.errors import Conflict, Invalid, NotFound
from app.ml import circuit as circ
from app.ml.parameters import SWEEPABLE
from app.ml.tasks import TASK_BY_KEY
from app.models.base import utcnow
from app.models.core import Target
from app.models.jobs import ExperimentSweep, Job, SweepPoint, TrainingRun
from app.realtime.events import emit
from app.services import audit
from app.services.jobs import JobService

HARDWARE_MAX_SAMPLES = 64  # real hardware is for small demonstration runs only (queue + cost)
HARDWARE_MAX_EPOCHS = 3
MAX_SWEEP_RUNS = 100


@dataclass(slots=True)
class LabConfig:
    property_key: str
    feature_map: str = "angle"
    qubits: int = 8
    layers: int = 2
    entanglement: str = "ring"
    backend: str = "simulator"
    noise_p: float = 0.0
    seed: int = 0
    epochs: int = 40
    members: int = 1
    train_fraction: float = 1.0
    shots: int = 100
    device_arn: str | None = None
    target_id: uuid.UUID | None = None

    def circuit(self) -> circ.CircuitConfig:
        return circ.CircuitConfig(self.feature_map, self.qubits, self.layers, self.entanglement, self.backend, self.noise_p,
                                  shots=self.shots if self.backend == "real_hardware" else None, device_arn=self.device_arn)  # fmt: skip

    def validate(self) -> None:
        if self.property_key not in TASK_BY_KEY:
            raise Invalid(f"unknown property {self.property_key!r}")
        if self.target_id is not None and not isinstance(self.target_id, uuid.UUID):
            try:
                self.target_id = uuid.UUID(str(self.target_id))
            except (TypeError, ValueError) as exc:
                raise Invalid("target_id must be a UUID") from exc
        try:
            c = self.circuit()
        except ValueError as exc:
            raise Invalid(str(exc)) from exc
        if not 0 < self.train_fraction <= 1:
            raise Invalid("train_fraction must be in (0, 1]")
        if self.epochs < 1 or self.epochs > 300:
            raise Invalid("epochs must be between 1 and 300")
        if self.backend == "real_hardware":
            if self.epochs > HARDWARE_MAX_EPOCHS:
                raise Invalid(f"real hardware runs are small demonstrations: at most {HARDWARE_MAX_EPOCHS} epochs")
            if c.n_qubits > 8:
                raise Invalid("real hardware runs use at most 8 qubits")


class QuantumService:
    def __init__(self, db: AsyncSession):
        self.db = db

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
                          sweep_id=sweep[0] if sweep else None, sweep_point_index=sweep[1] if sweep else None)  # fmt: skip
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
        return {"id": str(run.id), "job_id": str(job.id), "target_id": str(run.target_id) if run.target_id else None,
                "status": job.status, "progress_pct": job.progress_pct, "config": run.settings,
                "metrics": run.metrics, "sweep_id": str(run.sweep_id) if run.sweep_id else None, "promoted_model_id": str(run.promoted_model_id) if run.promoted_model_id else None,
                "approved_by": str(run.approved_by) if run.approved_by else None, "error": job.error}  # fmt: skip

    async def test_model(self, user_id: uuid.UUID, run_id: uuid.UUID, smiles: str) -> dict:
        """Run this trained model, and its classical twin, on one new molecule. Any member of the project can do it."""
        import asyncio
        from pathlib import Path

        from app.clients.storage import get_storage
        from app.config import get_settings
        from app.ml.model_store import ensure_version
        from app.services.predictions import pinned_engine

        run = await self._run(user_id, run_id, "viewer")
        m = run.metrics or {}
        smiles = (smiles or "").strip()
        if not smiles or len(smiles) > 400:
            raise Invalid("give one SMILES of up to 400 characters")
        if not m.get("registry_version"):
            raise Conflict("this run has no trained model yet (it may still be running)")
        s = get_settings()
        root = Path(s.registry_dir or Path(s.local_storage_dir) / "models")
        out: dict = {}
        for label, name, version in (("quantum", "hqnn", m["registry_version"]), ("classical", "hqnn-classical", m.get("classical_registry_version"))):
            if not version:
                continue
            await ensure_version(get_storage(), root, name, version)
            pred = (await asyncio.to_thread(pinned_engine(str(root), name, version).predict, [smiles]))[0]
            if not pred.inchikey:
                raise Invalid(f"this structure cannot be scored: {'; '.join(pred.warnings) or 'rejected'}")
            t = pred.tasks.get(run.property_key)
            out[label] = {"version": version, "value": t.value if t else None, "confidence": t.confidence if t else None,
                          "confidence_label": t.confidence_label if t else None, "in_domain": pred.in_domain,
                          "max_similarity": pred.max_similarity, "warnings": pred.warnings}  # fmt: skip
        return {"run_id": str(run.id), "property": run.property_key, "smiles": smiles, "models": out}

    async def list_runs(self, user_id: uuid.UUID, project_id: uuid.UUID, limit: int = 100) -> list[TrainingRun]:
        await require_project(self.db, user_id, project_id, "viewer")
        q = select(TrainingRun).where(TrainingRun.project_id == project_id).limit(min(limit, 500))
        return list((await self.db.execute(q)).scalars())

    # ---- sweeps ------------------------------------------------------------------------------
    async def create_sweep(self, user_id: uuid.UUID, project_id: uuid.UUID, base: LabConfig, varying_param: str, values: list, seeds: int) -> dict:
        """Pick a parameter, a range and a seed count; the Lab creates one training run per point per
        seed as a batch of jobs and plots them together (the mechanism behind the ablations)."""
        await require_project(self.db, user_id, project_id, "editor")
        if varying_param not in SWEEPABLE:
            raise Invalid(f"cannot sweep {varying_param!r}; choose from {SWEEPABLE}")
        if not values:
            raise Invalid("a sweep needs at least one value")
        if not 1 <= seeds <= 10:
            raise Invalid("seeds must be between 1 and 10")
        if len(values) * seeds > MAX_SWEEP_RUNS:
            raise Invalid(f"a sweep is limited to {MAX_SWEEP_RUNS} runs; this would create {len(values) * seeds}")
        if varying_param == "backend" and "real_hardware" in values:
            raise Invalid("real hardware cannot be part of a sweep: launch it as a single approved run")
        sw = ExperimentSweep(project_id=project_id, varying_param=varying_param, seeds_per_point=seeds, created_by=user_id)
        self.db.add(sw)
        await self.db.flush()
        run_ids = []
        for i, v in enumerate(values):
            self.db.add(SweepPoint(sweep_id=sw.id, point_index=i, param_value=str(v)))
            for s in range(seeds):
                cfg = self._apply(base, varying_param, v, base.seed + s)
                run, _ = await self.start(user_id, project_id, cfg, sweep=(sw.id, i))
                run_ids.append(str(run.id))
        await audit.record(self.db, user_id, "experiment_sweep", sw.id, "create", after={"param": varying_param, "runs": len(run_ids)})
        return {"sweep_id": str(sw.id), "runs": run_ids, "n_runs": len(run_ids)}

    @staticmethod
    def _apply(base: LabConfig, param: str, value, seed: int) -> LabConfig:
        d = asdict(base)
        d["seed"] = seed
        if param == "noise_p":
            d["noise_p"] = float(value)
            d["backend"] = "noisy_simulator" if float(value) > 0 else "simulator"
        elif param in ("qubits", "layers"):
            d[param] = int(value)
        elif param == "train_fraction":
            d[param] = float(value)
        else:
            d[param] = value
        return LabConfig(**d)

    async def sweep_results(self, user_id: uuid.UUID, sweep_id: uuid.UUID) -> dict:
        """All runs of a sweep, grouped by point, with mean and std over seeds — ready to plot."""
        from app.ml.metrics import mean_std

        sw = (await self.db.execute(select(ExperimentSweep).where(ExperimentSweep.id == sweep_id))).scalar_one_or_none()
        if sw is None:
            raise NotFound("sweep not found")
        await require_project(self.db, user_id, sw.project_id, "viewer")
        points = (await self.db.execute(select(SweepPoint).where(SweepPoint.sweep_id == sweep_id).order_by(SweepPoint.point_index))).scalars().all()
        runs = (await self.db.execute(select(TrainingRun).where(TrainingRun.sweep_id == sweep_id))).scalars().all()
        out = []
        for p in points:
            mine = [r for r in runs if r.sweep_point_index == p.point_index]
            row = {"point": p.param_value, "runs": len(mine), "done": sum(1 for r in mine if r.metrics)}
            for model in ("quantum", "classical"):
                vals = [((r.metrics or {}).get(model) or {}).get("primary") for r in mine]
                ms = mean_std([v for v in vals if v is not None])
                row[model] = {"mean": ms.mean, "std": ms.std, "n": ms.n}
            out.append(row)
        return {"sweep_id": str(sweep_id), "varying_param": sw.varying_param, "seeds_per_point": sw.seeds_per_point, "points": out}

    # ---- promotion ---------------------------------------------------------------------------
    async def promote(self, user_id: uuid.UUID, run_id: uuid.UUID, override: bool = False) -> dict:
        """Promote only if the candidate beats production on the validation split. The UI shows the
        per-task table and `reason` when it does not; `override` is an explicit, audited choice."""
        from pathlib import Path

        from app.config import get_settings
        from app.ml.registry import Registry, RegistryError

        run = await self._run(user_id, run_id, "owner")
        version = (run.metrics or {}).get("registry_version")
        if not version:
            raise Conflict("this run has no trained model to promote (it may still be running)")
        s = get_settings()
        root = Path(s.registry_dir or Path(s.local_storage_dir) / "models")
        try:
            decision = Registry(root).promote("hqnn", version, override=override)
        except RegistryError as exc:
            raise Conflict(str(exc)) from exc
        if decision.promote:
            from app.models.ml import MLModel

            m = MLModel(name="hqnn", version=version, kind="hqnn", status="production", artifact_uri=str(root / "hqnn" / version))
            old = (await self.db.execute(select(MLModel).where(MLModel.name == "hqnn", MLModel.status == "production"))).scalars().all()
            for o in old:
                o.status = "archived"
            self.db.add(m)
            await self.db.flush()
            run.promoted_model_id = m.id
            await audit.record(self.db, user_id, "training_run", run.id, "promote", after={"version": version, "override": override})
        return decision.as_dict()
