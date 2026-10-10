from __future__ import annotations

import uuid

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.agents.discovery import DiscoveryService
from app.core.deps import Db, User_, require_project
from app.core.errors import NotFound
from app.agents.memory import MemoryService
from app.models.ai import ChatMessage, ChatSession, MemoryFact, ToolCall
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


class SessionPatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)  # "" goes back to the first question
    project_id: uuid.UUID | None = None
    move: bool = False  # true: set project_id (None = take the chat out of its project)


@router.get("/chat/sessions")
async def sessions(user: User_, db: Db, project_id: uuid.UUID | None = None) -> list[dict]:
    """The history list: newest first, each with a title (renamed, or the first question), its project
    and a message count. `project_id` lists one project's chats (the user's own: chats are private)."""
    q = select(ChatSession).where(ChatSession.user_id == user.id, ChatSession.deleted_at.is_(None))
    if project_id is not None:
        q = q.where(ChatSession.project_id == project_id)
    rows = (await db.execute(q.order_by(ChatSession.created_at.desc()).limit(200))).scalars().all()
    names = await _project_names(db, user.id, {s.project_id for s in rows if s.project_id})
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
         "title": (s.title or first.get(s.id) or "New chat")[:80], "messages": counts.get(s.id, 0), "last_at": (last.get(s.id) or s.created_at).isoformat(),
         "project_id": str(s.project_id) if s.project_id and s.project_id in names else None, "project_name": names.get(s.project_id)}
        for s in rows
    ]


async def _project_names(db, user_id: uuid.UUID, ids: set) -> dict:
    """Names of the projects among `ids` that the user can still see (removed from one → it is hidden)."""
    if not ids:
        return {}
    from app.models.core import Project, ProjectMember

    rows = (await db.execute(
        select(Project.id, Project.name).join(ProjectMember, ProjectMember.project_id == Project.id)
        .where(Project.id.in_(ids), Project.deleted_at.is_(None), ProjectMember.user_id == user_id, ProjectMember.accepted_at.is_not(None))
    )).all()  # fmt: skip
    return dict(rows)


@router.patch("/chat/sessions/{session_id}")
async def update_session(session_id: uuid.UUID, body: SessionPatch, user: User_, db: Db) -> dict:
    """Rename a chat, or move it into (or out of) a project, like dragging it into a Claude project."""
    cs = (await db.execute(select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user.id, ChatSession.deleted_at.is_(None)))).scalar_one_or_none()
    if cs is None:
        raise NotFound("chat session not found")
    if body.title is not None:
        cs.title = " ".join(body.title.split())[:200] or None
    if body.move:
        if body.project_id is not None:
            await require_project(db, user.id, body.project_id, "viewer")
        cs.project_id = body.project_id
    names = await _project_names(db, user.id, {cs.project_id} if cs.project_id else set())
    return {"id": str(cs.id), "title": cs.title, "project_id": str(cs.project_id) if cs.project_id else None, "project_name": names.get(cs.project_id)}


@router.get("/chat/sessions/{session_id}/messages")
async def messages(session_id: uuid.UUID, user: User_, db: Db) -> list[dict]:
    """History for a reconnect: re-sent from `chat_messages`, the source of truth."""
    if (await db.execute(select(ChatSession.id).where(ChatSession.id == session_id, ChatSession.user_id == user.id))).scalar_one_or_none() is None:
        raise NotFound("chat session not found")
    rows = (await db.execute(select(ChatMessage).where(ChatMessage.session_id == session_id, ChatMessage.deleted_at.is_(None)).order_by(ChatMessage.created_at))).scalars().all()
    return [{"id": str(m.id), "role": m.role, "content": m.content, "citations": m.citations, "confidence": m.confidence, "parent_id": str(m.parent_id) if m.parent_id else None, "created_at": m.created_at.isoformat(), "steps": m.steps or [], "thought_ms": m.thought_ms} for m in rows]


@router.get("/usage")
async def token_usage(user: User_, db: Db) -> dict:
    """The Settings meter: AI tokens used against the allowance (rolling day, calendar month), by source, last 30 days."""
    from app.services import usage

    return await usage.summary(db, user.id)


@router.get("/chat/messages/{message_id}/trace")
async def message_trace(message_id: uuid.UUID, user: User_, db: Db) -> dict:
    """Run details for one answer: every tool call (arguments, result summary, time taken), the tokens it
    used and how long the model thought. Only the chat's owner can read it."""
    row = (await db.execute(
        select(ChatMessage, ChatSession.user_id).join(ChatSession, ChatSession.id == ChatMessage.session_id).where(ChatMessage.id == message_id)
    )).one_or_none()  # fmt: skip
    if row is None or row[1] != user.id or row[0].deleted_at is not None:
        raise NotFound("message not found")
    m = row[0]
    calls = (await db.execute(select(ToolCall).where(ToolCall.message_id == message_id).order_by(ToolCall.created_at, ToolCall.id))).scalars().all()
    return {
        "message_id": str(m.id), "tokens_in": m.tokens_in, "tokens_out": m.tokens_out, "thought_ms": m.thought_ms,
        "tool_ms_total": sum(c.duration_ms or 0 for c in calls),
        "calls": [{"tool": c.tool, "args": c.args, "status": c.status, "result": c.result, "duration_ms": c.duration_ms} for c in calls],
    }  # fmt: skip


@router.get("/reports/{report_id}")
async def get_report(report_id: uuid.UUID, user: User_, db: Db) -> dict:
    rep, url = await ReportService(db).get(user.id, report_id)
    return {"id": str(rep.id), "title": rep.title, "content": rep.content, "pdf_url": url}


@router.get("/playbooks")
async def playbooks(user: User_) -> dict:
    """Playbooks are also exposed for manual launch (research-workspace.md "Workflow templates")."""
    from app.agents.playbooks import DESCRIPTIONS

    return DESCRIPTIONS


class MemoryIn(BaseModel):
    fact: str = Field(min_length=1, max_length=300)
    project_id: uuid.UUID | None = None  # None: personal, recalled everywhere


class MemoryPatch(BaseModel):
    fact: str = Field(min_length=1, max_length=300)


class MemorySettings(BaseModel):
    enabled: bool


def _fact(f, names: dict) -> dict:
    return {"id": str(f.id), "fact": f.fact, "created_at": f.created_at.isoformat(),
            "project_id": str(f.project_id) if f.project_id else None, "project_name": names.get(f.project_id)}  # fmt: skip


@router.get("/memory")
async def list_memory(user: User_, db: Db, project_id: uuid.UUID | None = None) -> list[dict]:
    """What the assistant remembers about this user: facts taken from their own words, nothing else.
    `project_id` narrows to that project's memory."""
    q = select(MemoryFact).where(MemoryFact.user_id == user.id)
    if project_id is not None:
        q = q.where(MemoryFact.project_id == project_id)
    rows = (await db.execute(q.order_by(MemoryFact.created_at.desc()).limit(200))).scalars().all()
    names = await _project_names(db, user.id, {f.project_id for f in rows if f.project_id})
    return [_fact(f, names) for f in rows if f.project_id is None or f.project_id in names]


@router.post("/memory", status_code=201)
async def add_memory(body: MemoryIn, user: User_, db: Db) -> dict:
    f = await MemoryService(db).add(user.id, body.fact, body.project_id)
    return _fact(f, await _project_names(db, user.id, {f.project_id} if f.project_id else set()))


@router.patch("/memory/{fact_id}")
async def edit_memory(fact_id: uuid.UUID, body: MemoryPatch, user: User_, db: Db) -> dict:
    f = await MemoryService(db).edit(user.id, fact_id, body.fact)
    return _fact(f, await _project_names(db, user.id, {f.project_id} if f.project_id else set()))


@router.get("/memory/settings")
async def memory_settings(user: User_, db: Db) -> dict:
    return {"enabled": await MemoryService(db).enabled(user.id)}


@router.put("/memory/settings")
async def set_memory_settings(body: MemorySettings, user: User_, db: Db) -> dict:
    """Off: nothing is recalled or remembered. What is already stored stays until the user deletes it."""
    await MemoryService(db).set_enabled(user.id, body.enabled)
    return {"enabled": body.enabled}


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
