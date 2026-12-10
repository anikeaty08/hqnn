"""The agent carries on by itself when a job it started has finished, with no page open.

A job started from an agent chat is tied to that chat (`jobs.chat_session_id`). A loop in every API task looks
for such jobs that have ended, claims them so only one task acts, and sends the chat one follow-up turn that
says what finished. The agent then reads the result and does the next step of its plan; if that starts another
job, the same thing happens again until the plan is done."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import timedelta

from sqlalchemy import func, select, update

from app.agents.progress import is_fresh
from app.core.db import session_scope
from app.core.errors import AppError
from app.models.ai import ChatSession
from app.models.base import utcnow
from app.models.jobs import Job

log = logging.getLogger(__name__)

ENDED = ("succeeded", "failed", "cancelled")
LOOK_BACK = timedelta(hours=24)  # a job that ended longer ago than this is left alone
POLL_S = 10
MAX_PER_HOUR = 20  # one chat resumes itself at most this often: a plan that never ends must not run all night
_RUNNING: set[asyncio.Task] = set()  # strong references: the loop holds tasks weakly


async def attach(job_id: str, session_id: uuid.UUID | None) -> None:
    """Tie a job the agent just started to the chat it started it in."""
    if session_id is None:
        return
    async with session_scope() as db:
        await db.execute(update(Job).where(Job.id == uuid.UUID(str(job_id))).values(chat_session_id=session_id))


def _sentence(job: Job) -> str:
    result = json.dumps(job.result, default=str)[:1500] if job.result else "no result"
    if job.status != "succeeded":
        return f"- {job.kind.replace('_', ' ')} (job {job.id}) {job.status}: {(job.error or 'no reason given')[:300]}"
    return f"- {job.kind.replace('_', ' ')} (job {job.id}) succeeded. Result: {result}"


def message_for(jobs: list[Job]) -> str:
    lines = "\n".join(_sentence(j) for j in jobs)
    return ("[Automatic update, the user is not watching] A job you started has ended:\n" + lines +
            "\nRead what it produced and carry on with the next task in your plan. If a job failed, say why and try a sensible alternative. "
            "When every task is done, give the user the findings and the next steps.")  # fmt: skip


def _to_sockets(user_id: uuid.UUID):
    from app.realtime.hub import hub

    async def out(frame: dict) -> None:  # a page open on this task sees it live; any other page picks the answer up from the chat
        for conn in hub.connections(user_id):
            conn.offer(frame)

    return out


async def _resume(user_id: uuid.UUID, session_id: uuid.UUID, agent_mode: str | None, text: str) -> None:
    from app.agents.ws_handlers import ask_service

    try:
        await ask_service().send(user_id, text, session_id, None, None, _to_sockets(user_id), agent_mode=agent_mode)
    except AppError as exc:  # still answering, allowance used up, chat gone: nothing to do now
        log.info("chat %s was not resumed: %s", session_id, exc.message)
    except Exception:
        log.exception("resuming chat %s failed", session_id)


async def resume_finished() -> int:
    """One pass. Returns how many chats were sent back to work."""
    now = utcnow()
    async with session_scope() as db:
        rows = (await db.execute(
            select(Job, ChatSession).join(ChatSession, ChatSession.id == Job.chat_session_id)
            .where(Job.chat_resumed_at.is_(None), Job.status.in_(ENDED), Job.finished_at > now - LOOK_BACK, ChatSession.deleted_at.is_(None))
            .order_by(Job.finished_at).limit(60)
        )).all()  # fmt: skip
        by_chat: dict[uuid.UUID, tuple[ChatSession, list[uuid.UUID]]] = {}
        for job, chat in rows:
            if is_fresh(chat.working):  # the chat is answering right now: try again next pass
                continue
            by_chat.setdefault(chat.id, (chat, []))[1].append(job.id)
        recent = dict((await db.execute(
            select(Job.chat_session_id, func.count()).where(Job.chat_session_id.in_(list(by_chat) or [None]), Job.chat_resumed_at > now - timedelta(hours=1)).group_by(Job.chat_session_id)
        )).all())  # fmt: skip
    started = 0
    for chat_id, (chat, job_ids) in by_chat.items():
        claimed: list[uuid.UUID] = []
        async with session_scope() as db:
            for jid in job_ids:  # only one API task wins each job
                res = await db.execute(update(Job).where(Job.id == jid, Job.chat_resumed_at.is_(None)).values(chat_resumed_at=utcnow()))
                if res.rowcount:
                    claimed.append(jid)
            ended = (await db.execute(select(Job).where(Job.id.in_(claimed)).order_by(Job.finished_at))).scalars().all() if claimed else []
            for job in ended:
                db.expunge(job)
        if not ended:
            continue
        if recent.get(chat_id, 0) >= MAX_PER_HOUR:
            log.warning("chat %s has resumed itself %d times this hour; leaving it", chat_id, recent[chat_id])
            continue
        task = asyncio.create_task(_resume(chat.user_id, chat_id, chat.agent_mode, message_for(list(ended))))
        _RUNNING.add(task)
        task.add_done_callback(_RUNNING.discard)
        started += 1
    return started


async def follow_jobs(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await resume_finished()
        except Exception:  # noqa: BLE001 - never let one bad pass end the loop
            log.warning("job follow-up pass failed", exc_info=True)
        try:
            await asyncio.wait_for(stop.wait(), timeout=POLL_S)
        except TimeoutError:
            pass
