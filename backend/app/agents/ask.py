"""Ask AI: a streamed request on a result (ai-agents.md). Read-only, seconds long, state in
`chat_sessions` / `chat_messages`.

The model run is behind a small `AskRunner` protocol so the flow — session, guardrails, streaming,
persistence, citations, memory, token accounting — is tested without a model; `LangGraphRunner`
(app/agents/graph) is the production runner."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from collections.abc import AsyncIterator
from typing import Any, Protocol

from sqlalchemy import func, select

from app.agents import gate, guardrails, instructions, relevance
from app.agents.context import AppContext
from app.agents.memory import MemoryService, format_for_instructions, memory_store
from app.services import usage as usage_service
from app.agents.progress import TurnProgress, push_inbox
from app.agents.project_context import build_project_context
from app.agents.session import AgentSession
from app.agents.steps import StepRecorder
from app.agents.subjects import format_subject, load_subject
from app.agents.wiring import AskAnswer
from app.agents import paused
from app.config import get_settings
from app.core.db import session_scope
from app.core.errors import AppError, Invalid, NotFound, QuotaExceeded
from app.core.deps import require_project
from app.models.ai import ChatMessage, ChatMessageRevision, ChatSession, ToolCall
from app.models.base import utcnow
from app.realtime.events import emit
from app.services import audit

log = logging.getLogger(__name__)


class AskRunner(Protocol):
    def stream(self, ctx: AppContext, session: AgentSession, user_text: str, stricter: bool) -> AsyncIterator[tuple[str, Any]]:
        """Yields ("token", str) | ("tool_call", dict) | ("final", AskAnswer) | ("usage", (in, out)) |
        ("blocked", "input"|"output")."""
        ...


_TASK_WORDS = re.compile(r"\b(find|generate|design|dock|screen|train|report|compare|optimi[sz]e|analy[sz]e|rank|shortlist|improve|suggest|propose|plan|build|run)\b", re.I)


def wants_a_plan(text: str) -> bool:
    """Plan mode owes a task list for a real task, not for "hii" or a one-line question."""
    return len(text.split()) >= 5 and bool(_TASK_WORDS.search(text))


PROVIDER_RETRIES = 2
RETRY_BACKOFF_S = 1.5
# Errors that say "try again" rather than "this request is wrong": dropped connections, timeouts, an
# overloaded or rate-limited provider. Matched by class name so this module never imports LiteLLM.
_TRANSIENT = {"APIConnectionError", "APITimeoutError", "Timeout", "TimeoutError", "InternalServerError", "ServiceUnavailableError",
              "BadGatewayError", "RateLimitError", "MidStreamFallbackError", "ServerDisconnectedError", "ClientConnectionError",
              "ConnectionError", "ConnectionResetError", "RemoteProtocolError", "ReadTimeout", "ConnectTimeout"}  # fmt: skip


def is_transient(exc: BaseException) -> bool:
    seen = 0
    while exc is not None and seen < 5:  # look through wrapped causes too
        if any(c.__name__ in _TRANSIENT for c in type(exc).__mro__):
            return True
        exc, seen = exc.__cause__ or exc.__context__, seen + 1
    return False


def _default_runner() -> AskRunner:
    from app.agents.graph.runner import LangGraphRunner

    return LangGraphRunner()


class AskService:
    def __init__(self, runner: AskRunner | None = None, on_topic=None):
        self.runner = runner or _default_runner()
        self.on_topic = on_topic or relevance.llm_on_topic
        self.s = get_settings()

    async def _session(self, user_id: uuid.UUID, session_id: uuid.UUID | None, subject: dict | None, project_id: uuid.UUID | None, agent_mode: str | None = None) -> tuple[uuid.UUID, uuid.UUID | None, str | None]:
        """The client names a new chat with its own UUID before the first message (as ChatGPT/Claude do),
        so every frame is addressed to one chat from the start and two chats can never be confused.
        An id that already exists must belong to this user; otherwise it is "not found", never revealed."""
        async with session_scope() as db:
            if session_id is not None:
                cs = (await db.execute(select(ChatSession).where(ChatSession.id == session_id))).scalar_one_or_none()
                if cs is not None:
                    if cs.user_id != user_id or cs.deleted_at is not None:
                        raise NotFound("chat session not found")
                    if cs.agent_mode != agent_mode:
                        cs.agent_mode = agent_mode  # the mode can be switched mid-conversation (None = back to a plain chat)
                    return cs.id, cs.project_id, cs.agent_mode  # a chat stays in the project it was started (or moved) in
            if project_id is not None:
                await require_project(db, user_id, project_id, "viewer")
            cs = ChatSession(id=session_id or uuid.uuid4(), user_id=user_id, project_id=project_id, subject_kind=(subject or {}).get("kind"),
                             subject_id=uuid.UUID(subject["id"]) if subject and subject.get("id") and subject.get("kind") != "chart" else None, agent_mode=agent_mode)  # fmt: skip
            db.add(cs)
            await db.flush()
            await audit.record(db, user_id, "chat_session", cs.id, "create")
            return cs.id, cs.project_id, cs.agent_mode

    async def send(self, user_id: uuid.UUID, text: str, session_id: uuid.UUID | None, subject: dict | None, project_id: uuid.UUID | None, out,
                   parent_id: uuid.UUID | None = None, edit_of: uuid.UUID | None = None, agent_mode: str | None = None, approved: list[dict] | None = None) -> dict:
        """Run one turn. While it runs the chat carries a marker of what it is doing, so closing the page does not lose it."""
        if agent_mode in ("normal", "auto") and session_id is not None and await self._steer(user_id, session_id, text, parent_id, out):
            return {"session_id": str(session_id), "queued": True}  # the agent is working: it reads this at its next step
        progress = TurnProgress()
        try:
            return await self._turn(progress, user_id, text, session_id, subject, project_id, out, parent_id, edit_of, agent_mode, approved)
        finally:
            await progress.end()

    async def _turn(self, progress: TurnProgress, user_id: uuid.UUID, text: str, session_id: uuid.UUID | None, subject: dict | None, project_id: uuid.UUID | None, out,
                    parent_id: uuid.UUID | None, edit_of: uuid.UUID | None, agent_mode: str | None, approved: list[dict] | None) -> dict:
        """The turn itself. `out(frame: dict)` pushes frames to the user's socket (token streaming goes
        straight to the socket this task holds; it does not need NOTIFY)."""
        usage_service.current_user.set(user_id)  # the relevance check and the turn record their tokens to this user
        sid, project_id, agent_mode = await self._session(user_id, session_id, subject, project_id, agent_mode)
        try:
            await usage_service.check_allowance(user_id)
        except QuotaExceeded:
            if agent_mode not in ("normal", "auto"):
                raise
            return await self._queue_for_tokens(user_id, sid, text, parent_id, edit_of, out)  # an agent waits for its allowance instead of failing
        await progress.begin(sid, text)
        async with session_scope() as db:
            has_history = (await db.execute(select(func.count()).select_from(ChatMessage).where(ChatMessage.session_id == sid, ChatMessage.role == "assistant", ChatMessage.deleted_at.is_(None)))).scalar_one() > 0
            loaded = await load_subject(db, user_id, subject)  # permission-checked; not visible → NotFound
            project = await build_project_context(db, user_id, project_id, text)  # membership re-checked every turn
            remembering = await MemoryService(db).enabled(user_id)
            facts = await self._recall(db, user_id, text, project_id) if remembering else []
        # A subject on screen makes any question on-topic. A conversation or a project only makes a short reply ("okay", "why?") on-topic:
        # a new question with no drug-discovery words ("who is virat") goes to the model's yes/no check, however long the chat is.
        verdict = guardrails.classify_request(text, has_subject=loaded is not None or ((has_history or project is not None) and guardrails.is_followup(text)))
        if verdict.off_topic and len(text) <= 8000 and await self.on_topic(text):  # the keyword pre-check was unsure; the model decides
            verdict = guardrails.InputVerdict(True)
        parent = await self._parent_for(sid, parent_id, edit_of)
        user_msg = await self._store(sid, "user", text, None, None, parent=parent)
        if not verdict.allowed:
            reply = guardrails.REFUSALS["injection" if verdict.injection else "off_topic"]
            await audit.record_standalone(user_id, "chat_session", sid, "input_blocked", {"injection": verdict.injection})
            mid = await self._store(sid, "assistant", reply, [], "low", parent=user_msg)
            await out({"type": "chat.done", "message_id": str(mid), "session_id": str(sid), "citations": [], "confidence": "low", "refused": True, "text": reply})
            return {"message_id": str(mid), "refused": True}

        ctx = AppContext(user_id, project_id, session_id=sid, mode="ask", agent_mode=agent_mode, has_subject=loaded is not None)
        ctx.approved = [gate.fingerprint(str(a.get("tool", "")), a.get("args") or {}) for a in (approved or []) if isinstance(a, dict)] if agent_mode == "normal" else []
        ctx.trusted_context = [text, json.dumps((loaded or {}).get("summary", {}), default=str), *facts, instructions.REFERENCE_SHEET,
                               *(project.trusted() if project else [])]  # fmt: skip
        ctx.extra_instructions = format_subject(loaded) and "\n\n" + format_subject(loaded)
        ctx.extra_instructions += (project.as_instructions() if project else "") + format_for_instructions(facts)
        answer, usage = None, (0, 0)
        bad_numbers = 0
        rec = StepRecorder()
        provider_retries = 0
        pause = None
        for attempt in range(3):  # output guardrail: retry with a corrective instruction, then refuse
            blocked = None
            while True:  # a dropped connection is retried here without using up a guardrail attempt
                try:
                    async for kind, val in self.runner.stream(ctx, AgentSession(sid, tip=parent, exclude=user_msg, branch=True), text, stricter=attempt >= 1):
                        if kind == "token":
                            rec.token(val)
                            await progress.beat(rec.steps)
                            await out({"type": "chat.token", "session_id": str(sid), "text": val})
                        elif kind == "tool_call":
                            rec.tool(val.get("tool", ""))
                            await progress.note(kind, val, rec.steps)
                            await out({"type": "chat.tool_call", "session_id": str(sid), **val})
                        elif kind == "approval":
                            await progress.note(kind, val, rec.steps)
                            await out({"type": "chat.approval", "session_id": str(sid), **val})
                        elif kind == "job":
                            await progress.note(kind, val, rec.steps)
                            await out({"type": "chat.job", "session_id": str(sid), **val})
                        elif kind == "question":
                            await progress.note(kind, val, rec.steps)
                            await out({"type": "chat.question", "session_id": str(sid), **val})
                        elif kind == "plan":
                            rec.plan(val)
                            await progress.note(kind, val, rec.steps)
                            await out({"type": "chat.plan", "session_id": str(sid), "items": val})
                        elif kind == "usage":
                            usage = (usage[0] + val[0], usage[1] + val[1])  # every attempt is billed, not just the last
                        elif kind == "final":
                            answer = val
                        elif kind == "blocked":
                            blocked = val
                        elif kind == "paused":
                            pause = val
                    break
                except AppError:
                    raise
                except Exception as exc:  # model provider unreachable or misconfigured
                    if is_transient(exc) and provider_retries < PROVIDER_RETRIES:
                        provider_retries += 1
                        log.warning("ask: transient model error (%s); retry %d of %d", type(exc).__name__, provider_retries, PROVIDER_RETRIES)
                        answer, blocked = None, None
                        rec.reset("retry")
                        await out({"type": "chat.reset", "session_id": str(sid), "reason": "retry"})  # drop the half-streamed draft
                        await asyncio.sleep(RETRY_BACKOFF_S * provider_retries)
                        continue
                    log.exception("ask: model call failed")  # the turn fails, the socket stays up
                    await out({"type": "chat.error", "session_id": str(sid), "code": "model_unavailable",
                               "message": "The AI model could not be reached. Check the model configuration and credentials, then try again."
                               if not is_transient(exc) else "The AI model kept dropping the connection. Try again in a moment."})  # fmt: skip
                    return {"session_id": str(sid), "error": "model_unavailable"}
            if pause is not None:
                break
            if blocked == "input":
                answer = AskAnswer(text=guardrails.REFUSALS["off_topic"], confidence="low")
                break
            if blocked == "output":
                ctx.force_tool = True
                answer = None
                rec.reset("unverified")
                await out({"type": "chat.reset", "session_id": str(sid), "reason": "unverified"})  # the discarded draft was already streamed
                ctx.tool_results = ctx.tool_results  # keep what tools returned; the retry may use it
                continue
            if answer is not None:
                if ctx.agent_mode == "plan" and not ctx.plan and attempt < 2 and wants_a_plan(text):  # plan mode owes a task list: no list, no answer
                    log.info("ask: plan mode answered without a task list; retrying")
                    ctx.extra_instructions += "\n\nYou have not written the task list. Call update_plan now with every step pending, then give your short answer."
                    ctx.force_tool = True
                    rec.reset("plan")
                    await out({"type": "chat.reset", "session_id": str(sid), "reason": "plan"})
                    answer = None
                    continue
                if ctx.agent_mode != "plan" and guardrails.looks_like_plan(answer.text) and attempt < 2:
                    log.info("ask: model returned a plan instead of an answer; retrying")
                    ctx.extra_instructions += "\n\n" + guardrails.PLAN_RETRY
                    ctx.force_tool = True
                    rec.reset("plan")
                    await out({"type": "chat.reset", "session_id": str(sid), "reason": "plan"})
                    answer = None
                    continue
                v = guardrails.check_output(answer.text, ctx.tool_results, ctx.trusted_context)
                if v.ok:
                    break
                if attempt < 2:
                    ctx.extra_instructions += "\n\n" + guardrails.STRICT_RETRY
                ctx.force_tool = True
                log.info("output guardrail: %d untraced numbers %s in %r", len(v.untraced), v.untraced, answer.text[:400])
                answer = None
                rec.reset("unverified")
                await out({"type": "chat.reset", "session_id": str(sid), "reason": "unverified"})
                bad_numbers += 1
                if bad_numbers >= 2:  # one corrective retry for untraced numbers, then refuse
                    break
        if pause is not None:
            return await self._pause_turn(user_id, sid, user_msg, text, ctx, rec, usage, pause, out)
        if answer is None:
            answer = AskAnswer(text=guardrails.OUTPUT_REFUSAL, confidence="low")
        elif not ctx.tool_results and answer.confidence == "high":
            answer = answer.model_copy(update={"confidence": "medium"})  # nothing was looked up, so "high" is unearned
        citations = self._citations(answer, ctx)
        steps, thought_ms = rec.finish(ctx.tool_log)
        mid = await self._store(sid, "assistant", answer.text, citations, answer.confidence, parent=user_msg, tokens=usage,
                                steps=steps, thought_ms=thought_ms)  # fmt: skip
        await self._trace(sid, mid, ctx.tool_log)
        if not getattr(self.runner, "records_usage", False):  # the graph runner records each model call itself, as it happens
            await usage_service.record(user_id, "ask", self.s.openai_model, usage[0], usage[1], session_id=sid)
        async with session_scope() as db:
            changed = {"saved": [], "forgotten": []}
            if remembering:  # facts come from the user's own words only, and stay in this chat's project
                changed = await self._learn(db, user_id, text, sid, project_id)
            await emit(db, user_id, "chat.done", {"session_id": str(sid), "message_id": str(mid)})
        if changed["saved"] or changed["forgotten"]:
            await out({"type": "chat.memory", "session_id": str(sid), **changed})
        await out({"type": "chat.done", "message_id": str(mid), "session_id": str(sid), "citations": citations, "confidence": answer.confidence,
                   "text": answer.text, "steps": steps, "thought_ms": thought_ms})  # fmt: skip
        return {"message_id": str(mid), "session_id": str(sid)}

    async def _steer(self, user_id: uuid.UUID, sid: uuid.UUID, text: str, parent_id: uuid.UUID | None, out) -> bool:
        """The agent is already working in this chat: leave it the message, to be read at its next step. False if it is not working."""
        async with session_scope() as db:
            cs = (await db.execute(select(ChatSession).where(ChatSession.id == sid))).scalar_one_or_none()
            if cs is None or cs.user_id != user_id or cs.deleted_at is not None:
                return False
        if not await push_inbox(sid, text):
            return False
        parent = await self._parent_for(sid, parent_id, None)
        mid = await self._store(sid, "user", text, None, None, parent=parent)
        await out({"type": "chat.queued", "session_id": str(sid), "message_id": str(mid)})
        return True

    async def _queue_for_tokens(self, user_id: uuid.UUID, sid: uuid.UUID, text: str, parent_id, edit_of, out) -> dict:
        """The allowance is used up before the agent even starts: keep the request, and start it when the allowance is back."""
        parent = await self._parent_for(sid, parent_id, edit_of)
        user_msg = await self._store(sid, "user", text, None, None, parent=parent)
        at = await usage_service.frees_at(user_id)
        return await self._wait_message(user_id, sid, user_msg, paused.resume_text(None, text), at, "daily limit reached", [], out)

    async def _pause_turn(self, user_id: uuid.UUID, sid: uuid.UUID, user_msg: uuid.UUID, text: str, ctx: AppContext, rec, usage, pause: dict, out) -> dict:
        """The allowance ran out in the middle of the task: save where it was, queue it, and tell the user plainly."""
        steps, _ = rec.finish(ctx.tool_log)
        at = None
        if pause.get("resume_at"):
            from datetime import datetime

            at = datetime.fromisoformat(pause["resume_at"])
        return await self._wait_message(user_id, sid, user_msg, paused.resume_text(ctx, text), at, pause.get("reason", ""), steps, out)

    async def _wait_message(self, user_id, sid, user_msg, resume: str, at, reason: str, steps: list[dict], out) -> dict:
        when, place = await paused.create(user_id, sid, at, resume, reason)
        shown = when.strftime("%d %b %H:%M UTC")
        reply = (f"I've paused: the AI token allowance is used up ({reason or 'daily limit'}). Everything done so far is saved. "
                 f"I'll carry on by myself at **{shown}**" + (f" (number {place} in the queue)" if place > 1 else "") + ". You can close this page; the work and the results will be here when you come back.")  # fmt: skip
        mid = await self._store(sid, "assistant", reply, [], "medium", parent=user_msg, steps=steps)
        async with session_scope() as db:
            await emit(db, user_id, "chat.done", {"session_id": str(sid), "message_id": str(mid)})
        await out({"type": "chat.paused", "session_id": str(sid), "resume_at": when.isoformat(), "place": place})
        await out({"type": "chat.done", "message_id": str(mid), "session_id": str(sid), "citations": [], "confidence": "medium", "text": reply, "steps": steps, "thought_ms": 0})
        return {"message_id": str(mid), "session_id": str(sid), "paused": True}

    @staticmethod
    def _citations(answer: AskAnswer, ctx: AppContext) -> list[dict]:
        """Citations the model chose, restricted to sources a tool actually returned (a made-up
        citation is dropped), plus nothing it did not look up."""
        known = {c["id"]: c for c in ctx.citations}
        by_url = {c["url"]: c for c in ctx.citations if c.get("url")}
        out = []
        for c in answer.citations:
            hit = known.get(c.id) or (by_url.get(c.url) if c.url else None)
            if hit and hit not in out:
                out.append(hit)
        return out

    async def _store(self, sid: uuid.UUID, role: str, content: str, citations, confidence, parent: uuid.UUID | None = None,
                     tokens: tuple[int, int] | None = None, steps: list[dict] | None = None, thought_ms: int | None = None) -> uuid.UUID:
        async with session_scope() as db:
            m = ChatMessage(session_id=sid, role=role, content=content, citations=citations, confidence=confidence, parent_id=parent,
                            tokens_in=tokens[0] if tokens else None, tokens_out=tokens[1] if tokens else None,
                            steps=steps or None, thought_ms=thought_ms)  # fmt: skip
            db.add(m)
            await db.flush()
            return m.id

    @staticmethod
    async def _recall(db, user_id: uuid.UUID, text: str, project_id: uuid.UUID | None) -> list[str]:
        try:
            return await memory_store(db).recall(user_id, text, project_id)
        except Exception:  # noqa: BLE001 - memory is background context: an outage must not fail the answer
            log.exception("memory recall failed")
            return []

    @staticmethod
    async def _learn(db, user_id: uuid.UUID, text: str, sid: uuid.UUID, project_id: uuid.UUID | None) -> dict:
        try:
            return await memory_store(db).learn(user_id, text, sid, project_id)
        except Exception:  # noqa: BLE001
            log.exception("memory update failed")
            return {"saved": [], "forgotten": []}

    @staticmethod
    async def _trace(sid: uuid.UUID, message_id: uuid.UUID, tool_log: list[dict]) -> None:
        """Every tool call of the turn, as it ran: arguments, a result summary, time taken. The run-details
        view and audits read these; the model's own words are in the message."""
        if not tool_log:
            return
        async with session_scope() as db:
            for e in tool_log[:100]:
                db.add(ToolCall(session_id=sid, message_id=message_id, tool=e["tool"], args=e.get("args") or {}, status="done" if e.get("ok", True) else "error",
                                result={"summary": e.get("result"), "detail": e.get("detail")}, duration_ms=e.get("ms")))  # fmt: skip

    async def _parent_for(self, sid: uuid.UUID, parent_id: uuid.UUID | None, edit_of: uuid.UUID | None) -> uuid.UUID | None:
        """Where a new user message hangs in the conversation tree. An edit is a sibling of the edited
        message (same parent), so the old version and its answer stay reachable. A reply names the
        message it follows; with neither, it follows the newest message (older clients)."""
        async with session_scope() as db:
            if edit_of is not None:
                m = (await db.execute(select(ChatMessage).where(ChatMessage.id == edit_of, ChatMessage.session_id == sid, ChatMessage.role == "user"))).scalar_one_or_none()
                if m is None:
                    raise NotFound("message not found")
                return m.parent_id
            if parent_id is not None:
                ok = (await db.execute(select(ChatMessage.id).where(ChatMessage.id == parent_id, ChatMessage.session_id == sid, ChatMessage.deleted_at.is_(None)))).scalar_one_or_none()
                if ok is None:
                    raise NotFound("message not found")
                return parent_id
            return (await db.execute(select(ChatMessage.id).where(ChatMessage.session_id == sid, ChatMessage.deleted_at.is_(None)).order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(1))).scalar_one_or_none()

    async def edit(self, user_id: uuid.UUID, message_id: uuid.UUID, text: str) -> dict:
        """Edit-and-resend: the old text is kept as a revision; the next turn sees the new one."""
        async with session_scope() as db:
            m = await self._own_message(db, user_id, message_id)
            if m.role != "user":
                raise Invalid("only your own messages can be edited")
            n = (await db.execute(select(func.count()).select_from(ChatMessageRevision).where(ChatMessageRevision.message_id == m.id))).scalar_one()
            db.add(ChatMessageRevision(message_id=m.id, revision_no=n + 1, content=m.content))
            m.content = text
            await emit(db, user_id, "chat.message_edited", {"message_id": str(m.id), "session_id": str(m.session_id), "text": text})
            return {"message_id": str(m.id), "session_id": str(m.session_id)}

    async def delete(self, user_id: uuid.UUID, message_id: uuid.UUID) -> None:
        async with session_scope() as db:
            m = await self._own_message(db, user_id, message_id)
            m.deleted_at = utcnow()
            await audit.record(db, user_id, "chat_message", m.id, "delete")
            await emit(db, user_id, "chat.message_deleted", {"message_id": str(m.id), "session_id": str(m.session_id)})

    async def _own_message(self, db, user_id: uuid.UUID, message_id: uuid.UUID) -> ChatMessage:
        m = (await db.execute(select(ChatMessage).where(ChatMessage.id == message_id, ChatMessage.deleted_at.is_(None)))).scalar_one_or_none()
        if m is None:
            raise NotFound("message not found")
        owner = (await db.execute(select(ChatSession.user_id).where(ChatSession.id == m.session_id))).scalar_one_or_none()
        if owner != user_id:
            raise NotFound("message not found")
        return m


_ = (AppError, instructions)
