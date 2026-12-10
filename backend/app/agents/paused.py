"""Agent runs that wait for their owner's token allowance, and the loop that carries them on.

When a user's allowance runs out in the middle of a task, the agent does not fail and does not lose its place: the
run is saved here with the time the allowance frees up and a note of the task list and the work done. A loop in every
API task looks for runs whose time has come and sends the chat back to work, oldest first, a few at a time across all
users. If the allowance is still short it simply waits again."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select

from app.agents.context import AppContext
from app.agents.progress import is_fresh
from app.config import get_settings
from app.core.db import session_scope
from app.models.ai import AgentPause, ChatSession
from app.models.base import as_utc, utcnow

log = logging.getLogger(__name__)
POLL_S = 30
_RUNNING: set[asyncio.Task] = set()


def resume_text(ctx: AppContext | None, request: str) -> str:
    """What the agent is told when it carries on: the request, its task list and the work already done, so it does not start over."""
    lines = ["[Automatic update, the user is not watching] Your AI token allowance ran out while you were working and has now reset. Carry on."]
    lines.append(f"The task you were given: {request[:1500]}")
    if ctx is not None and ctx.plan:
        lines.append("Your task list when you stopped:\n" + "\n".join(f"- [{i.get('status')}] {i.get('text')}" for i in ctx.plan))
    if ctx is not None and ctx.tool_log:
        done = [f"- {e['tool']}" + (f" ({e['detail']})" if e.get("detail") else "") + (f": {e['result']}" if e.get("result") else "") for e in ctx.tool_log[-12:]]
        lines.append("Work already done (do not repeat it; read the project for the results):\n" + "\n".join(done))
    lines.append("Finish every remaining task, then give the user the findings and next steps.")
    return "\n".join(lines)


async def create(user_id: uuid.UUID, session_id: uuid.UUID, resume_at: datetime | None, text: str, reason: str = "") -> tuple[datetime, int]:
    """Queue the chat. Returns when it resumes and its place in the queue (1 = next)."""
    at = resume_at or utcnow() + timedelta(hours=1)
    async with session_scope() as db:
        await db.execute(delete(AgentPause).where(AgentPause.session_id == session_id))
        db.add(AgentPause(user_id=user_id, session_id=session_id, resume_at=at, text=text, reason=reason[:200] or None))
        await db.flush()
        ahead = (await db.execute(select(func.count()).select_from(AgentPause).where(AgentPause.resume_at < at))).scalar_one()
    return at, int(ahead) + 1


async def _busy() -> int:
    async with session_scope() as db:
        rows = (await db.execute(select(ChatSession.working).where(ChatSession.working.is_not(None)))).scalars().all()
    return sum(1 for w in rows if is_fresh(w))


async def resume_due() -> int:
    """One pass. Returns how many chats were sent back to work."""
    from app.agents.continuation import _resume

    room = get_settings().agent_runs_at_once - await _busy()
    if room <= 0:
        return 0
    async with session_scope() as db:
        due = (await db.execute(select(AgentPause).where(AgentPause.resume_at <= utcnow()).order_by(AgentPause.created_at).limit(room))).scalars().all()
        picked = [(p.id, p.user_id, p.session_id, p.text) for p in due]
    started = 0
    for pid, user_id, sid, text in picked:
        async with session_scope() as db:  # only one API task wins each run
            won = (await db.execute(delete(AgentPause).where(AgentPause.id == pid))).rowcount
            chat = (await db.execute(select(ChatSession).where(ChatSession.id == sid, ChatSession.deleted_at.is_(None)))).scalar_one_or_none()
            mode = chat.agent_mode if chat else None
        if not won or chat is None:
            continue
        task = asyncio.create_task(_resume(user_id, sid, mode, text))
        _RUNNING.add(task)
        task.add_done_callback(_RUNNING.discard)
        started += 1
    return started


async def follow(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await resume_due()
        except Exception:  # noqa: BLE001 - never let one bad pass end the loop
            log.warning("paused-run pass failed", exc_info=True)
        try:
            await asyncio.wait_for(stop.wait(), timeout=POLL_S)
        except TimeoutError:
            pass


_ = as_utc
