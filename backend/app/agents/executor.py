"""The real step executor: maps each Discovery tool onto the same services the website uses.

Read tools run inline. Job tools (screening, generation, docking, training) *start* a job and return
`status='job'` so the step parks on it; the runner wakes the run when the job finishes. The agent
gets no special path — it calls `UploadService.confirm`, `GenerationService.start`, … like a user."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.agents.context import AppContext
from app.agents.discovery import StepOutcome
from app.agents.tool_impl import READ_IMPLS
from app.core.errors import AppError
from app.models.ai import AgentRun, AgentStep
from app.models.core import ProjectMolecule
from app.models.jobs import Job
from app.services.molecules import MoleculeService
from app.services.reports import ReportService


def _nonempty(res: dict) -> bool:
    return bool(res) and not res.get("error") and any(v for k, v in res.items() if k not in ("label", "note"))


class RealExecutor:
    async def execute(self, db, run: AgentRun, step: AgentStep) -> StepOutcome:
        args, tool = dict(step.args or {}), step.tool
        ctx = AppContext(run.user_id, run.project_id, agent_run_id=run.id, mode="discovery")
        try:
            if tool in READ_IMPLS and tool not in ("filter_results", "predict_properties"):
                res = await READ_IMPLS[tool](ctx, **args)
                return StepOutcome("done", step.summary or tool, {"result": res}, 0, useful=_nonempty(res))
            if tool == "predict_properties":
                from app.services.predictions import PredictionService

                out = []
                for s in args["smiles"]:
                    rep = await PredictionService(db).predict(run.user_id, s, run.project_id)
                    out.append({"smiles": rep.smiles, "values": {k: round(v["value"], 4) for k, v in rep.predictions.items()}})
                return StepOutcome("done", f"predicted {len(out)} molecules", {"result": {"molecules": out, "n_predicted": len(out)}}, 0, useful=bool(out))
            if tool == "filter_results":
                from app.services.screening import ScreeningService

                cs = uuid.UUID(args.get("constraint_set_id") or str(run.constraint_set_id))
                rows = await ScreeningService(db).reapply(run.user_id, run.project_id, cs)
                top = rows[: int(args.get("top_k", 20))]
                res = {"n_evaluated": len(rows), "n_passed_hard": sum(1 for r in rows if r["passed_hard"]), "top": top}
                return StepOutcome("done", f"{res['n_passed_hard']} of {len(rows)} pass every hard rule", {"result": res}, 0, useful=bool(rows))
            if tool == "start_screening":
                from app.services.uploads import UploadService

                r = await UploadService(db).confirm(run.user_id, uuid.UUID(args["upload_id"]), uuid.UUID(args["constraint_set_id"]))
                return StepOutcome("job", f"screening {r['n_molecules']} molecules", {"job_id": r["job_id"]}, 0, child_job_id=uuid.UUID(r["job_id"]))
            if tool == "start_generation":
                from app.services.generation import GenerationRequest, GenerationService

                seed_smiles = args.get("seed_smiles")
                req = GenerationRequest(run.project_id, uuid.UUID(args["constraint_set_id"]), args.get("mode", "seed"),
                                        uuid.UUID(args["seed_molecule_id"]) if args.get("seed_molecule_id") else None, seed_smiles,
                                        args.get("scaffold_smiles"),
                                        target_id=uuid.UUID(args["target_id"]) if args.get("target_id") else None,
                                        count=int(args.get("count", 100)), rounds=int(args.get("rounds", 5)))  # fmt: skip
                _, job = await GenerationService(db).start(run.user_id, req, idempotency_key=f"agent-step:{step.id}")
                return StepOutcome("job", "generating candidates", {"job_id": str(job.id)}, 0, child_job_id=job.id)
            if tool == "run_docking":
                from app.services.docking import DockingService

                ids = await self._molecules(db, run, step, args)
                job = await DockingService(db).start_many(run.user_id, run.project_id, ids, args.get("pdb_id"), uuid.UUID(args["target_id"]) if args.get("target_id") else None)
                return StepOutcome("job", f"docking {len(ids)} molecules", {"job_id": str(job.id), "n_ligands": len(ids)}, 0, child_job_id=job.id)
            if tool == "start_training":
                from app.services.quantum import LabConfig, QuantumService

                _, job = await QuantumService(db).start(run.user_id, run.project_id, LabConfig(**args))
                return StepOutcome("job", "training a model next to its classical baseline", {"job_id": str(job.id)}, 0, child_job_id=job.id)
            if tool == "save_to_project":
                ids = await self._molecules(db, run, step, args)
                for mid in ids:
                    await MoleculeService(db).add_to_project(run.project_id, mid, run.user_id)
                    await MoleculeService(db).set_stage(run.project_id, mid, args.get("stage", "shortlisted"), None)
                return StepOutcome("done", f"saved {len(ids)} molecules as {args.get('stage', 'shortlisted')}", {"result": {"n_saved": len(ids)}}, 0, useful=bool(ids))
            if tool == "make_report":
                rid = await ReportService(db).write_agent_report(run)
                run.report_id = rid
                return StepOutcome("done", "wrote the research report", {"result": {"report_id": str(rid)}}, step.est_cents)
        except AppError as exc:
            return StepOutcome("failed", f"{exc.code}: {exc.message}", {"error": exc.code}, 0, useful=False)
        return StepOutcome("failed", f"no executor for {tool}", useful=False)

    async def _molecules(self, db, run: AgentRun, step: AgentStep, args: dict) -> list[uuid.UUID]:
        """The molecules a step acts on: ids from the most recent filter step, else the project's
        molecules at `stage` (the shortlist), capped at top_k."""
        k = int(args.get("top_k", 10))
        prior = (await db.execute(select(AgentStep).where(AgentStep.agent_run_id == run.id, AgentStep.step_no < step.step_no, AgentStep.tool == "filter_results", AgentStep.status == "done").order_by(AgentStep.step_no.desc()).limit(1))).scalar_one_or_none()
        if prior and prior.result_ref:
            top = prior.result_ref.get("result", {}).get("top", [])
            ids = [uuid.UUID(r["molecule_id"]) for r in top if r.get("passed_hard")][:k]
            if ids:
                return ids
        stage = args.get("stage", "shortlisted")
        rows = (await db.execute(select(ProjectMolecule.molecule_id).where(ProjectMolecule.project_id == run.project_id, ProjectMolecule.stage == stage, ProjectMolecule.deleted_at.is_(None)).limit(k))).scalars().all()
        return list(rows)


_ = Job
