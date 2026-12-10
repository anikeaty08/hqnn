"""Actions on the project's molecules: save, screen, keep or drop."""

from __future__ import annotations

from app.agents.actions.common import MAX_SAVE, _constraint_set, _molecule_ids, _project, _project_smiles
from app.agents.context import AppContext
from app.core.db import session_scope
from app.core.deps import require_project
from app.core.errors import Invalid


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


async def screen_molecules(ctx: AppContext, smiles: list[str] | None = None, constraints: str | None = None, stage: str | None = None, offset: int = 0) -> dict:
    """Screen molecules against a constraint set right now: up to 100 given as SMILES, or up to 100 of the project's own at a stage
    (the reply says how many remain, so a longer list is screened in turns). Larger libraries can also use the Batch Screening page."""
    from app.services.screening import ScreeningService

    pid = _project(ctx)
    smiles = [s.strip() for s in (smiles or []) if s and s.strip()][:100]
    remaining = None
    from_stage = stage if not smiles else None
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
        if not smiles and stage:
            smiles, total = await _project_smiles(db, ctx, stage, offset, 100)
            remaining = max(0, total - offset - len(smiles))
            picked = len(smiles)
        if not smiles:
            raise Invalid("give the molecules to screen (SMILES), or a stage to take them from")
        cs, cs_name = await _constraint_set(db, ctx, pid, None, constraints)
        rows = await ScreeningService(db).screen_chunk(ctx.user_id, pid, smiles, [None] * len(smiles), cs, None)
    if from_stage:  # screened molecules leave their stage, so what is left starts where this page started
        async with session_scope() as db:
            _, now_total = await _project_smiles(db, ctx, from_stage, 0, 1)
        moved = now_total < total
        remaining = max(0, now_total - (0 if moved else offset + picked))
        next_offset = 0 if moved else offset + picked
    keep = ("mol_weight", "logp", "tpsa", "qed_exact", "sa_score")
    out = [{"smiles": r.smiles, "passed": r.passed_hard, "failed_rules": r.failed_rules, "score": None if r.soft_score is None else round(r.soft_score, 3),
            "values": {k: round(r.values[k], 2) for k in keep if k in r.values}} for r in rows]
    return {"status": "done", "constraints": cs_name, "screened": len(out), "passed": sum(1 for r in out if r["passed"]), "molecules": out,
            "note": "screened molecules are now in the project at the 'screened' stage",
            **({"remaining": remaining, "next_offset": next_offset, "next": f"{remaining} more at this stage: call screen_molecules again with stage and offset={next_offset}"} if remaining else {})}


async def decide_molecule(ctx: AppContext, smiles: str, decision: str, reason: str) -> dict:
    """Record the team's keep or drop call on one molecule, with why."""
    from app.services.molecules import MoleculeService
    from app.services.workspace.board import BoardService

    pid = _project(ctx)
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
        molecules = MoleculeService(db)
        m = await molecules.get_or_create(smiles)
        await molecules.add_to_project(pid, m.id, ctx.user_id)
        await BoardService(db).decide(ctx.user_id, pid, m.id, decision, reason)
        return {"status": "done", "decision": decision, "reason": reason}
