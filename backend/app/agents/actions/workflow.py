"""Start the full discovery workflow: the server works through the Path's seven steps and reports back in this chat."""

from __future__ import annotations

from app.agents.actions.common import _project
from app.agents.context import AppContext
from app.core.db import session_scope
from app.core.deps import require_project


async def run_workflow(ctx: AppContext, goal: str | None = None, seed_name: str | None = None, seed_smiles: str | None = None, target: str | None = None,
                       pdb_id: str | None = None, constraints: str | None = None, count: int = 100) -> dict:
    from app.workflow import runner

    pid = _project(ctx)
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
    params = {"goal": (goal or "").strip()[:2000] or None, "seed_name": (seed_name or "").strip()[:120] or None, "seed_smiles": (seed_smiles or "").strip()[:500] or None,
              "target": (target or "").strip()[:200] or None, "pdb_id": (pdb_id or "").strip().upper()[:4] or None, "constraints": constraints, "count": max(10, min(int(count), 300))}
    run_id = await runner.start(ctx.user_id, pid, ctx.session_id, params)
    return {"status": "started", "run_id": str(run_id), "what": "the full workflow",
            "next": "tell the user the workflow is running on the server and the Path card on the project page shows each step; the summary arrives in this chat when it ends. Then stop: do not repeat any step yourself."}
