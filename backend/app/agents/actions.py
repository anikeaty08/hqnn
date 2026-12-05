"""The chat agent's action tools: plain async functions over the same services the website uses, so the
agent has no special path (it starts a generation or a docking job exactly as a user would).
Each opens its own short transaction. Jobs return at once with a job id; the conversation continues
when the job finishes."""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy import select

from app.agents.context import AppContext
from app.core.db import session_scope
from app.core.errors import Invalid
from app.models.core import ProjectMolecule
from app.core.deps import require_project

MAX_SAVE = 50


def _project(ctx: AppContext) -> uuid.UUID:
    if ctx.project_id is None:
        raise Invalid("open a project first: the agent acts inside one project")
    return ctx.project_id


def _key(ctx: AppContext, name: str, args: dict) -> str:
    """One request, one job: a retried tool call cannot start the same job twice."""
    raw = f"{ctx.session_id}:{name}:{sorted(args.items(), key=lambda kv: kv[0])}"
    return "chat:" + hashlib.sha256(raw.encode()).hexdigest()[:40]


async def generate_candidates(ctx: AppContext, seed_smiles: str | None = None, scaffold_smiles: str | None = None, constraint_set_id: str | None = None,
                              count: int = 100, rounds: int = 5) -> dict:
    from app.services.constraints import ConstraintService
    from app.services.generation import GenerationRequest, GenerationService

    pid = _project(ctx)
    if not (seed_smiles or scaffold_smiles):
        raise Invalid("give a seed molecule (seed_smiles) or a scaffold (scaffold_smiles)")
    args = {"seed_smiles": seed_smiles, "scaffold_smiles": scaffold_smiles, "constraint_set_id": constraint_set_id, "count": count, "rounds": rounds}
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
        if constraint_set_id:
            cs = uuid.UUID(constraint_set_id)
        else:
            presets = await ConstraintService(db).list_presets(ctx.user_id, pid)
            if not presets:
                raise Invalid("this project has no constraint set; create one first")
            cs = presets[0].id
        req = GenerationRequest(pid, cs, "scaffold" if scaffold_smiles else "seed", None, seed_smiles, scaffold_smiles, count=max(1, min(int(count), 500)), rounds=max(1, min(int(rounds), 10)))
        _, job = await GenerationService(db).start(ctx.user_id, req, idempotency_key=_key(ctx, "generate_candidates", args))
        return {"status": "started", "job_id": str(job.id), "what": "generating candidate molecules", "next": "the user is notified when it finishes; then read it with get_job_result"}


async def _molecule_ids(db, ctx: AppContext, smiles: list[str] | None, stage: str, top_k: int) -> list[uuid.UUID]:
    from app.services.molecules import MoleculeService

    pid = _project(ctx)
    if smiles:
        out = []
        for s in smiles[:MAX_SAVE]:
            m = await MoleculeService(db).get_or_create(s)
            await MoleculeService(db).add_to_project(pid, m.id, ctx.user_id)
            out.append(m.id)
        return out
    rows = (await db.execute(select(ProjectMolecule.molecule_id).where(ProjectMolecule.project_id == pid, ProjectMolecule.stage == stage,
                                                                         ProjectMolecule.deleted_at.is_(None)).limit(top_k))).scalars().all()
    return list(rows)


async def dock_molecules(ctx: AppContext, pdb_id: str, smiles: list[str] | None = None, stage: str = "shortlisted", top_k: int = 5) -> dict:
    from app.services.docking import DockingService

    pid = _project(ctx)
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
        ids = await _molecule_ids(db, ctx, smiles, stage, max(1, min(int(top_k), 20)))
        if not ids:
            raise Invalid(f"no molecules to dock: none given and none at the '{stage}' stage")
        job = await DockingService(db).start_many(ctx.user_id, pid, ids, pdb_id.upper(), None)
        return {"status": "started", "job_id": str(job.id), "what": f"docking {len(ids)} molecules into {pdb_id.upper()}", "n_ligands": len(ids)}


async def save_to_project(ctx: AppContext, smiles: list[str], stage: str = "shortlisted") -> dict:
    from app.services.molecules import MoleculeService

    pid = _project(ctx)
    if not smiles:
        raise Invalid("give the molecules to save")
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
        ids = await _molecule_ids(db, ctx, smiles, stage, MAX_SAVE)
        for mid in ids:
            await MoleculeService(db).set_stage(pid, mid, stage, ctx.user_id)
        return {"status": "done", "saved": len(ids), "stage": stage}


ACTIONS = {"generate_candidates": generate_candidates, "dock_molecules": dock_molecules, "save_to_project": save_to_project}
