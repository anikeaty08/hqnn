"""Shared by the action modules: the current project, one-request-one-job keys, picking rules and molecules."""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy import or_, select

from app.agents.context import AppContext
from app.core.errors import Invalid
from app.models.core import ProjectMolecule

MAX_SAVE = 50
DEFAULT_PRESET = "Oral drug"


def _project(ctx: AppContext) -> uuid.UUID:
    if ctx.project_id is None:
        raise Invalid("open a project first: the agent acts inside one project")
    return ctx.project_id


def _key(ctx: AppContext, name: str, args: dict) -> str:
    """One request, one job: a retried tool call cannot start the same job twice."""
    raw = f"{ctx.session_id}:{name}:{sorted(args.items(), key=lambda kv: kv[0])}"
    return "chat:" + hashlib.sha256(raw.encode()).hexdigest()[:40]


async def _constraint_set(db, ctx: AppContext, pid: uuid.UUID, constraint_set_id: str | None, name: str | None) -> tuple[uuid.UUID, str]:
    """The constraint set to use: one named by id or name, else "Oral drug". If the built-in presets are missing they
    are created, so the agent never stops with "create a constraint set first"."""
    from app.services.constraints import ConstraintService

    svc = ConstraintService(db)
    presets = await svc.list_presets(ctx.user_id, pid)
    if not presets:
        await svc.seed_presets()
        presets = await svc.list_presets(ctx.user_id, pid)
    if constraint_set_id:
        want = uuid.UUID(constraint_set_id)
        return want, next((p.name for p in presets if p.id == want), "your constraint set")
    wanted = (name or DEFAULT_PRESET).strip().lower()
    pick = next((p for p in presets if (p.name or "").lower() == wanted), None) or next((p for p in presets if p.name == DEFAULT_PRESET), None) or (presets[0] if presets else None)
    if pick is None:
        raise Invalid("no constraint set is available")
    return pick.id, pick.name


async def _project_smiles(db, ctx: AppContext, stage: str, offset: int, limit: int) -> tuple[list[str], int]:
    """SMILES of the project's molecules at a stage (dropped ones left out), one page, and how many are in the stage."""
    from sqlalchemy import func

    from app.models.core import Molecule

    where = (ProjectMolecule.project_id == _project(ctx), ProjectMolecule.stage == stage, ProjectMolecule.deleted_at.is_(None), or_(ProjectMolecule.decision.is_(None), ProjectMolecule.decision != "drop"))
    total = (await db.execute(select(func.count()).select_from(ProjectMolecule).where(*where))).scalar_one()
    rows = (await db.execute(select(Molecule.canonical_smiles).select_from(ProjectMolecule).join(Molecule, Molecule.id == ProjectMolecule.molecule_id).where(*where)
                             .order_by(ProjectMolecule.added_at, ProjectMolecule.id).offset(max(0, offset)).limit(limit))).scalars().all()
    return list(rows), total


async def _molecule_ids(db, ctx: AppContext, smiles: list[str] | None, stage: str, top_k: int) -> list[uuid.UUID]:
    from app.services.molecules import MoleculeService

    pid = _project(ctx)  # molecules the team dropped are not picked up again
    if smiles:
        out = []
        for s in smiles[:MAX_SAVE]:
            m = await MoleculeService(db).get_or_create(s)
            await MoleculeService(db).add_to_project(pid, m.id, ctx.user_id)
            out.append(m.id)
        return out
    rows = (await db.execute(select(ProjectMolecule.molecule_id).where(ProjectMolecule.project_id == pid, ProjectMolecule.stage == stage,
                                                                         ProjectMolecule.deleted_at.is_(None),
                                                                         or_(ProjectMolecule.decision.is_(None), ProjectMolecule.decision != "drop")).limit(top_k))).scalars().all()
    return list(rows)
