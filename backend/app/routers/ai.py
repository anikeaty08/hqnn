from __future__ import annotations

import uuid

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.agents.discovery import DiscoveryService
from app.core.deps import Db, User_
from app.core.errors import NotFound
from app.agents.memory import MemoryService
from app.models.ai import ChatMessage, ChatSession, MemoryFact
from app.services.reports import ReportService

router = APIRouter(tags=["ai"])


class ProposeIn(BaseModel):
    project_id: uuid.UUID
    goal: str = Field(min_length=3, max_length=4000)
    budget_cents: int = Field(ge=0, le=1_000_000)
    playbook: str | None = Field(default=None, pattern="^(screen|optimise|dock|explain|report)$")
    params: dict = Field(default_factory=dict)
    constraint_set_id: uuid.UUID | None = None


class ApprovePlanIn(BaseModel):
    drop_steps: list[int] = Field(default_factory=list)
    budget_cents: int | None = Field(default=None, ge=0, le=1_000_000)


class BudgetIn(BaseModel):
    budget_cents: int = Field(ge=1, le=1_000_000)


@router.post("/agent/runs", status_code=201)
async def propose(body: ProposeIn, user: User_, db: Db) -> dict:
    """Goal → plan. The planner returns a plan; it does not act. Approve it to run."""
    run, plan = await DiscoveryService(db).propose(user.id, body.project_id, body.goal, body.budget_cents, body.params, body.playbook, body.constraint_set_id)
    return {"run_id": str(run.id), **plan.as_dict()}


@router.get("/agent/runs/{run_id}")
async def run_state(run_id: uuid.UUID, user: User_, db: Db) -> dict:
    return await DiscoveryService(db).state(user.id, run_id)


@router.post("/agent/runs/{run_id}/approve", status_code=202)
async def approve_plan(run_id: uuid.UUID, body: ApprovePlanIn, user: User_, db: Db) -> dict:
    run = await DiscoveryService(db).approve_plan(user.id, run_id, body.drop_steps, body.budget_cents)
    return {"run_id": str(run.id), "status": run.status, "job_id": str(run.job_id)}


@router.post("/agent/steps/{step_id}/approve", status_code=202)
async def approve_step(step_id: uuid.UUID, user: User_, db: Db) -> dict:
    """An approval gate: records who and when."""
    s = await DiscoveryService(db).approve_step(user.id, step_id)
    return {"step_id": str(s.id), "approved_by": str(s.approved_by)}


@router.post("/agent/runs/{run_id}/{action}", status_code=202)
async def control(run_id: uuid.UUID, action: str, user: User_, db: Db) -> dict:
    run = await DiscoveryService(db).control(user.id, run_id, action)
    return {"run_id": str(run.id), "status": run.status}


@router.post("/agent/runs/{run_id}/budget", status_code=202)
async def raise_budget(run_id: uuid.UUID, body: BudgetIn, user: User_, db: Db) -> dict:
    run = await DiscoveryService(db).raise_budget(user.id, run_id, body.budget_cents)
    return {"run_id": str(run.id), "status": run.status, "budget_cents": run.budget_cents}


@router.get("/chat/sessions")
async def sessions(user: User_, db: Db) -> list[dict]:
    """The history list: newest first, each with a title taken from the first question and a message count."""
    rows = (await db.execute(select(ChatSession).where(ChatSession.user_id == user.id, ChatSession.deleted_at.is_(None)).order_by(ChatSession.created_at.desc()).limit(100))).scalars().all()
    ids = [s.id for s in rows]
    first: dict = {}
    counts: dict = {}
    last: dict = {}
    if ids:
        msgs = (await db.execute(select(ChatMessage.session_id, ChatMessage.role, ChatMessage.content, ChatMessage.created_at).where(ChatMessage.session_id.in_(ids), ChatMessage.deleted_at.is_(None)).order_by(ChatMessage.created_at))).all()
        for sid, role, content, at in msgs:
            counts[sid] = counts.get(sid, 0) + 1
            last[sid] = at
            if role == "user" and sid not in first:
                first[sid] = content
    return [
        {"id": str(s.id), "subject_kind": s.subject_kind, "subject_id": str(s.subject_id) if s.subject_id else None, "created_at": s.created_at.isoformat(),
         "title": (first.get(s.id) or "New chat")[:80], "messages": counts.get(s.id, 0), "last_at": (last.get(s.id) or s.created_at).isoformat()}
        for s in rows
    ]


@router.get("/chat/sessions/{session_id}/messages")
async def messages(session_id: uuid.UUID, user: User_, db: Db) -> list[dict]:
    """History for a reconnect: re-sent from `chat_messages`, the source of truth."""
    if (await db.execute(select(ChatSession.id).where(ChatSession.id == session_id, ChatSession.user_id == user.id))).scalar_one_or_none() is None:
        raise NotFound("chat session not found")
    rows = (await db.execute(select(ChatMessage).where(ChatMessage.session_id == session_id, ChatMessage.deleted_at.is_(None)).order_by(ChatMessage.created_at))).scalars().all()
    return [{"id": str(m.id), "role": m.role, "content": m.content, "citations": m.citations, "confidence": m.confidence, "parent_id": str(m.parent_id) if m.parent_id else None, "created_at": m.created_at.isoformat()} for m in rows]


@router.get("/reports/{report_id}")
async def get_report(report_id: uuid.UUID, user: User_, db: Db) -> dict:
    rep, url = await ReportService(db).get(user.id, report_id)
    return {"id": str(rep.id), "title": rep.title, "content": rep.content, "pdf_url": url}


@router.get("/playbooks")
async def playbooks(user: User_) -> dict:
    """Playbooks are also exposed for manual launch (research-workspace.md "Workflow templates")."""
    from app.agents.playbooks import DESCRIPTIONS

    return DESCRIPTIONS


@router.get("/memory")
async def list_memory(user: User_, db: Db) -> list[dict]:
    """What the assistant remembers about this user: facts taken from their own words, nothing else."""
    rows = (await db.execute(select(MemoryFact).where(MemoryFact.user_id == user.id).order_by(MemoryFact.created_at.desc()).limit(200))).scalars().all()
    return [{"id": str(f.id), "fact": f.fact, "created_at": f.created_at.isoformat()} for f in rows]


@router.delete("/memory/{fact_id}", status_code=204)
async def forget_fact(fact_id: uuid.UUID, user: User_, db: Db) -> None:
    f = (await db.execute(select(MemoryFact).where(MemoryFact.id == fact_id, MemoryFact.user_id == user.id))).scalar_one_or_none()
    if f is None:
        raise NotFound("memory not found")
    await db.delete(f)


@router.delete("/memory", status_code=204)
async def forget_everything(user: User_, db: Db) -> None:
    await MemoryService(db).forget_all(user.id)


_ = Response
