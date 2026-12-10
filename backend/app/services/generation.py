"""GenerationService: start a run, results, handoffs (generative-studio.md).

Objectives *are* a constraint set; the same service backs the manual UI and Discovery's
`start_generation` tool, so the agent gets no special path."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chem import constraints as cons
from app.core.deps import require_project
from app.core.errors import Invalid, NotFound
from app.models.jobs import GenerationCandidate, GenerationRun, Job
from app.models.core import Molecule, Target
from app.services import audit
from app.services.constraints import ConstraintService
from app.services.jobs import JobService
from app.services.molecules import MoleculeService
from rdkit import Chem

MODES = ("scratch", "seed", "scaffold")


@dataclass(slots=True)
class GenerationRequest:
    project_id: uuid.UUID
    constraint_set_id: uuid.UUID
    mode: str = "seed"
    seed_molecule_id: uuid.UUID | None = None
    seed_smiles: str | None = None
    scaffold_smiles: str | None = None
    target_id: uuid.UUID | None = None
    count: int = 100
    rounds: int = 5
    keep: int = 20
    seed: int = 0


class GenerationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def start(self, user_id: uuid.UUID, req: GenerationRequest, idempotency_key: str | None = None) -> tuple[GenerationRun, Job]:
        await require_project(self.db, user_id, req.project_id, "editor")
        if req.mode not in MODES:
            raise Invalid(f"mode must be one of {MODES}")
        if not (1 <= req.count <= 2000 and 1 <= req.rounds <= 30 and 1 <= req.keep <= 200):
            raise Invalid("count must be 1–2000, rounds 1–30, keep 1–200")
        cset = await ConstraintService(self.db).get(user_id, req.constraint_set_id)
        if req.target_id is not None:
            target = (await self.db.execute(select(Target.id).where(Target.id == req.target_id, Target.project_id == req.project_id))).scalar_one_or_none()
            if target is None:
                raise NotFound("target not found")
        seed_id = req.seed_molecule_id
        if req.mode == "seed":
            if seed_id is None and not req.seed_smiles:
                raise Invalid("seed mode needs a seed molecule")
            if seed_id is None:
                seed_id = (await MoleculeService(self.db).get_or_create(req.seed_smiles)).id  # type: ignore[arg-type]
            else:
                await MoleculeService(self.db).get(seed_id)
        scaffold_smiles = None
        if req.mode == "scaffold":
            if not req.scaffold_smiles:
                raise Invalid("scaffold mode needs scaffold_smiles")
            scaffold = Chem.MolFromSmiles(req.scaffold_smiles)
            if scaffold is None:
                raise Invalid("scaffold_smiles is not a valid molecular structure")
            scaffold_smiles = Chem.MolToSmiles(scaffold)
            seed_id = (await MoleculeService(self.db).get_or_create(scaffold_smiles)).id
        settings = {"count": req.count, "rounds": req.rounds, "keep": req.keep, "seed": req.seed}
        if scaffold_smiles:
            settings["scaffold_smiles"] = scaffold_smiles
        job = await JobService(self.db).create(user_id, "generation", {"mode": req.mode, **settings, "constraint_set_id": str(cset.id)},
                                               project_id=req.project_id, idempotency_key=idempotency_key)  # fmt: skip
        run = (await self.db.execute(select(GenerationRun).where(GenerationRun.job_id == job.id))).scalar_one_or_none()
        if run is None:
            run = GenerationRun(job_id=job.id, project_id=req.project_id, start_mode=req.mode, seed_molecule_id=seed_id,
                                constraint_set_id=cset.id, target_id=req.target_id, settings=settings)  # fmt: skip
            self.db.add(run)
            await self.db.flush()
        await audit.record(self.db, user_id, "generation_run", run.id, "create", after={"mode": req.mode})
        return run, job

    async def results(self, user_id: uuid.UUID, run_id: uuid.UUID, passed_only: bool = False, limit: int = 100) -> dict:
        run = (await self.db.execute(select(GenerationRun).where(GenerationRun.id == run_id))).scalar_one_or_none()
        if run is None:
            raise NotFound("generation run not found")
        await require_project(self.db, user_id, run.project_id, "viewer")
        q = select(GenerationCandidate, Molecule).join(Molecule, Molecule.id == GenerationCandidate.molecule_id).where(GenerationCandidate.run_id == run_id)
        if passed_only:
            q = q.where(GenerationCandidate.passed_hard.is_(True))
        rows = (await self.db.execute(q.order_by(GenerationCandidate.passed_hard.desc(), GenerationCandidate.score.desc()).limit(min(limit, 500)))).all()
        job = (await self.db.execute(select(Job).where(Job.id == run.job_id))).scalar_one()
        return {"run_id": str(run.id), "status": job.status, "funnel": (job.result or {}).get("funnel", []), "stopped_because": (job.result or {}).get("stopped_because"),
                "candidates": [{"molecule_id": str(m.id), "smiles": m.canonical_smiles, "round": c.round_number, "score": c.score, "passed_hard": c.passed_hard,
                                "novelty": c.novelty, "already_known": c.already_known, "confidence": c.confidence, "in_domain": c.in_domain,
                                "label": "already known" if c.already_known else "new"} for c, m in rows]}  # fmt: skip

    async def seed_from_failed(self, user_id: uuid.UUID, project_id: uuid.UUID, molecule_id: uuid.UUID, constraint_set_id: uuid.UUID,
                               values: dict[str, float]) -> GenerationRequest:  # fmt: skip
        """'Send to Generative Studio' on a failed candidate: seed a run with that molecule and flip the
        rules it failed into the objectives — a real handoff between Predict and the Studio."""
        rules = await ConstraintService(self.db).rules_of(constraint_set_id)
        ev = cons.evaluate(rules, values)
        failed = cons.flip_failed_to_objectives(ev)
        if not failed:
            raise Invalid("this molecule satisfies every constraint; nothing to optimise")
        cs = await ConstraintService(self.db).create(user_id, project_id, None, failed)
        return GenerationRequest(project_id=project_id, constraint_set_id=cs.id, mode="seed", seed_molecule_id=molecule_id)
