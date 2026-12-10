"""Sweeps: one training run per value per seed, plotted together."""

from __future__ import annotations

import uuid
from dataclasses import asdict

from sqlalchemy import select

from app.core.deps import require_project
from app.core.errors import Invalid, NotFound
from app.ml.parameters import SWEEPABLE
from app.models.jobs import ExperimentSweep, SweepPoint, TrainingRun
from app.services import audit
from app.services.quantum.config import MAX_SWEEP_RUNS, LabConfig


class SweepsMixin:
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
        sw = ExperimentSweep(project_id=project_id, varying_param=varying_param, seeds_per_point=seeds, created_by=user_id,
                             name=(base.name or "").strip()[:120] or None)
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

    async def list_sweeps(self, user_id: uuid.UUID, project_id: uuid.UUID) -> list[dict]:
        """Saved sweeps, newest first, so a page reload does not lose one."""
        await require_project(self.db, user_id, project_id, "viewer")
        rows = (await self.db.execute(select(ExperimentSweep).where(ExperimentSweep.project_id == project_id)
                                      .order_by(ExperimentSweep.created_at.desc()).limit(100))).scalars()
        return [{"sweep_id": str(s.id), "name": s.name, "varying_param": s.varying_param, "seeds_per_point": s.seeds_per_point,
                 "created_at": s.created_at.isoformat()} for s in rows]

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
        return {"name": sw.name, "sweep_id": str(sweep_id), "varying_param": sw.varying_param, "seeds_per_point": sw.seeds_per_point, "points": out}
