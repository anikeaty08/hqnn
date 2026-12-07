"""What the workflow does to the platform. The graph talks to this small interface, so a test can give it a fake."""

from __future__ import annotations

import asyncio
import uuid
from typing import Protocol

from sqlalchemy import select

from app.agents.actions import ACTIONS
from app.agents.context import AppContext
from app.core.db import session_scope
from app.models.ai import ChatMessage
from app.models.jobs import DockingRun, Job
from app.realtime.events import emit
from app.workflow.steps import JOB_WAIT_S


class Ops(Protocol):
    async def set_goal(self, goal: str) -> None: ...
    async def project_goal(self) -> str | None: ...
    async def smiles_of(self, name: str) -> str | None: ...
    async def find_structure(self, query: str) -> str | None: ...
    async def add_seed(self, smiles: str, name: str) -> None: ...
    async def generate(self, seed_smiles: str | None, constraints: str | None, count: int) -> str: ...
    async def wait(self, job_id: str) -> dict: ...
    async def screen_new(self, constraints: str | None) -> list[dict]: ...
    async def mark(self, smiles: list[str], stage: str) -> None: ...
    async def dock(self, pdb_id: str, top_k: int) -> str: ...
    async def dock_scores(self, job_id: str) -> list[dict]: ...
    async def route(self, smiles: str) -> str: ...
    async def decide(self, smiles: str, decision: str, reason: str) -> None: ...
    async def post(self, text: str) -> None: ...


class RealOps:
    def __init__(self, user_id: uuid.UUID, project_id: uuid.UUID, session_id: uuid.UUID | None):
        self.ctx = AppContext(user_id, project_id, session_id=session_id, mode="ask", agent_mode="auto")

    async def project_goal(self) -> str | None:
        from app.models.core import Project

        async with session_scope() as db:
            return (await db.execute(select(Project.goal).where(Project.id == self.ctx.project_id))).scalar_one_or_none() or None

    async def set_goal(self, goal: str) -> None:
        await ACTIONS["set_project_goal"](self.ctx, goal=goal)

    async def smiles_of(self, name: str) -> str | None:
        from app.clients import pubchem

        return (await pubchem.lookup_name(name)).smiles  # a name the workflow chose itself, not a structure the user pasted

    async def find_structure(self, query: str) -> str | None:
        from app.agents.tool_impl import READ_IMPLS

        entries = (await READ_IMPLS["pdb_structures"](self.ctx, query=query, limit=3)).get("entries") or []
        return entries[0]["pdb_id"] if entries else None

    async def add_seed(self, smiles, name) -> None:
        """The seed joins the project under its own name, so the molecules made from it are called "<name> analog N"."""
        from app.services.molecules import MoleculeService

        async with session_scope() as db:
            m = await MoleculeService(db).get_or_create(smiles)
            await MoleculeService(db).add_to_project(self.ctx.project_id, m.id, self.ctx.user_id, label=name[:60])

    async def generate(self, seed_smiles, constraints, count) -> str:
        return (await ACTIONS["generate_candidates"](self.ctx, seed_smiles=seed_smiles, constraints=constraints, count=count))["job_id"]

    async def wait(self, job_id: str) -> dict:
        jid, waited = uuid.UUID(job_id), 0
        while waited < JOB_WAIT_S:
            async with session_scope() as db:
                job = (await db.execute(select(Job).where(Job.id == jid))).scalar_one()
                if job.status in ("succeeded", "failed", "cancelled"):
                    return {"status": job.status, "result": job.result or {}, "error": job.error}
            await asyncio.sleep(10)
            waited += 10
        return {"status": "timeout", "result": {}, "error": "the job did not finish in time"}

    async def screen_new(self, constraints) -> list[dict]:
        rows: list[dict] = []
        for _ in range(20):  # 100 per call; screened molecules leave the stage, so the next call starts again at 0
            res = await ACTIONS["screen_molecules"](self.ctx, stage="new", constraints=constraints)
            rows += res["molecules"]
            if not res.get("remaining"):
                break
        return rows

    async def mark(self, smiles, stage) -> None:
        await ACTIONS["save_to_project"](self.ctx, smiles=smiles, stage=stage)

    async def dock(self, pdb_id, top_k) -> str:
        return (await ACTIONS["dock_molecules"](self.ctx, pdb_id=pdb_id, stage="shortlisted", top_k=top_k))["job_id"]

    async def dock_scores(self, job_id) -> list[dict]:
        from app.models.core import Molecule

        async with session_scope() as db:
            rows = (await db.execute(
                select(Molecule.canonical_smiles, DockingRun.best_score).select_from(DockingRun).join(Molecule, Molecule.id == DockingRun.molecule_id)
                .where(DockingRun.job_id == uuid.UUID(job_id), DockingRun.best_score.is_not(None))
            )).all()  # fmt: skip
        return sorted(({"smiles": s, "score": float(v)} for s, v in rows), key=lambda r: r["score"])  # more negative = tighter binding

    async def route(self, smiles) -> str:
        return (await ACTIONS["find_synthesis_route"](self.ctx, smiles=smiles))["job_id"]

    async def decide(self, smiles, decision, reason) -> None:
        await ACTIONS["decide_molecule"](self.ctx, smiles=smiles, decision=decision, reason=reason)

    async def post(self, text: str) -> None:
        sid = self.ctx.session_id
        if sid is None:
            return
        async with session_scope() as db:
            last = (await db.execute(select(ChatMessage.id).where(ChatMessage.session_id == sid, ChatMessage.deleted_at.is_(None)).order_by(ChatMessage.created_at.desc()).limit(1))).scalar_one_or_none()
            m = ChatMessage(session_id=sid, role="assistant", content=text, citations=[], confidence="medium", parent_id=last)
            db.add(m)
            await db.flush()
            await emit(db, self.ctx.user_id, "chat.done", {"session_id": str(sid), "message_id": str(m.id)})
