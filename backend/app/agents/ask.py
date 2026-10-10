"""Ask AI: a streamed request on a result (ai-agents.md). Read-only, seconds long, state in
`chat_sessions` / `chat_messages`.

The model run is behind a small `AskRunner` protocol so the flow — session, guardrails, streaming,
persistence, citations, memory, token accounting — is tested without a model; `SdkRunner` adapts the
Agents SDK for production."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any, Protocol

from sqlalchemy import func, select

from app.agents import guardrails, instructions, relevance
from app.agents.context import AppContext
from app.agents.memory import MemoryService, format_for_instructions
from app.agents.session import AgentSession
from app.agents.subjects import format_subject, load_subject
from app.agents.wiring import AskAnswer
from app.config import get_settings
from app.core.db import session_scope
from app.core.errors import AppError, Invalid, NotFound, QuotaExceeded
from app.core.deps import require_project
from app.models.ai import ChatMessage, ChatMessageRevision, ChatSession, TokenUsage
from app.models.base import utcnow
from app.realtime.events import emit
from app.services import audit

log = logging.getLogger(__name__)


class AskRunner(Protocol):
    def stream(self, ctx: AppContext, session: AgentSession, user_text: str, stricter: bool) -> AsyncIterator[tuple[str, Any]]:
        """Yields ("token", str) | ("tool_call", dict) | ("final", AskAnswer) | ("usage", (in, out)) |
        ("blocked", "input"|"output")."""
        ...


class SdkRunner:
    """Production runner on the OpenAI Agents SDK (Claude on Bedrock through LiteLLM)."""

    async def stream(self, ctx: AppContext, session: AgentSession, user_text: str, stricter: bool) -> AsyncIterator[tuple[str, Any]]:
        from agents import InputGuardrailTripwireTriggered, MaxTurnsExceeded, OutputGuardrailTripwireTriggered, Runner
        from openai.types.responses import ResponseTextDeltaEvent

        from app.agents.wiring import build_ask_agent

        events: list[tuple[str, dict]] = []

        async def collect(kind: str, payload: dict) -> None:
            events.append((kind, payload))

        agent = build_ask_agent(collect, force_tool=ctx.force_tool)
        if stricter:
            ctx.extra_instructions += "\n\n" + guardrails.STRICT_RETRY
        streamer = guardrails.JsonTextStreamer()
        try:
            result = Runner.run_streamed(agent, user_text, context=ctx, max_turns=get_settings().ask_max_turns, session=session)
            async for ev in result.stream_events():
                if ev.type == "raw_response_event" and getattr(ev.data, "type", "") == "response.created":
                    streamer.reset()  # a new model response: a new JSON answer to extract text from
                if ev.type == "raw_response_event" and isinstance(ev.data, ResponseTextDeltaEvent):
                    piece = streamer.feed(ev.data.delta)
                    if piece:
                        yield "token", piece
                while events:
                    k, p = events.pop(0)
                    if k == "chat.tool_call":
                        streamer.reset()
                        yield "tool_call", p
            final = result.final_output
            usage = result.context_wrapper.usage
            yield "usage", (usage.input_tokens, usage.output_tokens)
            yield "final", final if isinstance(final, AskAnswer) else AskAnswer(text=str(final))
        except InputGuardrailTripwireTriggered:
            yield "blocked", "input"
        except OutputGuardrailTripwireTriggered as exc:
            info = getattr(getattr(exc.guardrail_result, "output", None), "output_info", None)
            log.info("ask: output guardrail tripped; untraced numbers: %s", getattr(info, "untraced", info))
            yield "blocked", "output"
        except MaxTurnsExceeded:  # a polite partial answer, not a crash
            yield "final", AskAnswer(text="I ran out of steps before finishing. Here is what I found so far; ask a narrower question to continue.", confidence="low")


async def daily_tokens(user_id: uuid.UUID) -> int:
    async with session_scope() as db:
        since = utcnow() - timedelta(days=1)
        total = (await db.execute(select(func.coalesce(func.sum(TokenUsage.tokens_in + TokenUsage.tokens_out), 0)).where(TokenUsage.user_id == user_id, TokenUsage.created_at >= since))).scalar_one()
    return int(total)


class AskService:
    def __init__(self, runner: AskRunner | None = None, on_topic=None):
        self.runner = runner or SdkRunner()
        self.on_topic = on_topic or relevance.llm_on_topic
        self.s = get_settings()

    async def _session(self, user_id: uuid.UUID, session_id: uuid.UUID | None, subject: dict | None, project_id: uuid.UUID | None) -> uuid.UUID:
        """The client names a new chat with its own UUID before the first message (as ChatGPT/Claude do),
        so every frame is addressed to one chat from the start and two chats can never be confused.
        An id that already exists must belong to this user; otherwise it is "not found", never revealed."""
        async with session_scope() as db:
            if session_id is not None:
                cs = (await db.execute(select(ChatSession).where(ChatSession.id == session_id))).scalar_one_or_none()
                if cs is not None:
                    if cs.user_id != user_id or cs.deleted_at is not None:
                        raise NotFound("chat session not found")
                    return cs.id
            if project_id is not None:
                await require_project(db, user_id, project_id, "viewer")
            cs = ChatSession(id=session_id or uuid.uuid4(), user_id=user_id, project_id=project_id, subject_kind=(subject or {}).get("kind"),
                             subject_id=uuid.UUID(subject["id"]) if subject and subject.get("id") and subject.get("kind") != "chart" else None)  # fmt: skip
            db.add(cs)
            await db.flush()
            await audit.record(db, user_id, "chat_session", cs.id, "create")
            return cs.id

    async def send(self, user_id: uuid.UUID, text: str, session_id: uuid.UUID | None, subject: dict | None, project_id: uuid.UUID | None, out,
                   parent_id: uuid.UUID | None = None, edit_of: uuid.UUID | None = None) -> dict:
        """Run one turn. `out(frame: dict)` pushes frames to the user's socket (token streaming goes
        straight to the socket this task holds; it does not need NOTIFY)."""
        if await daily_tokens(user_id) >= self.s.daily_token_cap:
            raise QuotaExceeded("daily AI token limit reached; it resets in 24 hours")
        sid = await self._session(user_id, session_id, subject, project_id)
        async with session_scope() as db:
            # A follow-up inside a conversation that already got an answer is on-topic by context.
            has_history = (await db.execute(select(func.count()).select_from(ChatMessage).where(ChatMessage.session_id == sid, ChatMessage.role == "assistant", ChatMessage.deleted_at.is_(None)))).scalar_one() > 0
            loaded = await load_subject(db, user_id, subject)  # permission-checked; not visible → NotFound
            facts = await MemoryService(db).recall(user_id, text)
        verdict = guardrails.classify_request(text, has_subject=loaded is not None or has_history)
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

        ctx = AppContext(user_id, project_id, session_id=sid, mode="ask", has_subject=loaded is not None)
        ctx.trusted_context = [text, json.dumps((loaded or {}).get("summary", {}), default=str), *facts, instructions.REFERENCE_SHEET]
        ctx.extra_instructions = format_subject(loaded) and "\n\n" + format_subject(loaded)
        ctx.extra_instructions += format_for_instructions(facts)
        answer, usage = None, (0, 0)
        bad_numbers = 0
        for attempt in range(3):  # output guardrail: retry with a corrective instruction, then refuse
            blocked = None
            try:
                async for kind, val in self.runner.stream(ctx, AgentSession(sid, tip=parent, exclude=user_msg, branch=True), text, stricter=attempt >= 1):
                    if kind == "token":
                        await out({"type": "chat.token", "session_id": str(sid), "text": val})
                    elif kind == "tool_call":
                        await out({"type": "chat.tool_call", "session_id": str(sid), **val})
                    elif kind == "usage":
                        usage = val
                    elif kind == "final":
                        answer = val
                    elif kind == "blocked":
                        blocked = val
            except AppError:
                raise
            except Exception:  # model provider unreachable or misconfigured: the turn fails, the socket stays up
                log.exception("ask: model call failed")
                await out({"type": "chat.error", "session_id": str(sid), "code": "model_unavailable",
                           "message": "The AI model could not be reached. Check the model configuration and credentials, then try again."})  # fmt: skip
                return {"session_id": str(sid), "error": "model_unavailable"}
            if blocked == "input":
                answer = AskAnswer(text=guardrails.REFUSALS["off_topic"], confidence="low")
                break
            if blocked == "output":
                ctx.force_tool = True
                answer = None
                await out({"type": "chat.reset", "session_id": str(sid), "reason": "unverified"})  # the discarded draft was already streamed
                ctx.tool_results = ctx.tool_results  # keep what tools returned; the retry may use it
                continue
            if answer is not None:
                if guardrails.looks_like_plan(answer.text) and attempt < 2:
                    log.info("ask: model returned a plan instead of an answer; retrying")
                    ctx.extra_instructions += "\n\n" + guardrails.PLAN_RETRY
                    ctx.force_tool = True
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
                await out({"type": "chat.reset", "session_id": str(sid), "reason": "unverified"})
                bad_numbers += 1
                if bad_numbers >= 2:  # one corrective retry for untraced numbers, then refuse
                    break
        if answer is None:
            answer = AskAnswer(text=guardrails.OUTPUT_REFUSAL, confidence="low")
        elif not ctx.tool_results and answer.confidence == "high":
            answer = answer.model_copy(update={"confidence": "medium"})  # nothing was looked up, so "high" is unearned
        citations = self._citations(answer, ctx)
        mid = await self._store(sid, "assistant", answer.text, citations, answer.confidence, parent=user_msg, tokens=usage)
        async with session_scope() as db:
            db.add(TokenUsage(user_id=user_id, session_id=sid, model=self.s.bedrock_model_id, tokens_in=usage[0], tokens_out=usage[1]))
            await MemoryService(db).update_from_turn(user_id, text, sid)  # facts come from the user's own words only
            await emit(db, user_id, "chat.done", {"session_id": str(sid), "message_id": str(mid)})
        await out({"type": "chat.done", "message_id": str(mid), "session_id": str(sid), "citations": citations, "confidence": answer.confidence, "text": answer.text})
        return {"message_id": str(mid), "session_id": str(sid)}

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

    async def _store(self, sid: uuid.UUID, role: str, content: str, citations, confidence, parent: uuid.UUID | None = None, tokens: tuple[int, int] | None = None) -> uuid.UUID:
        async with session_scope() as db:
            m = ChatMessage(session_id=sid, role=role, content=content, citations=citations, confidence=confidence, parent_id=parent,
                            tokens_in=tokens[0] if tokens else None, tokens_out=tokens[1] if tokens else None)  # fmt: skip
            db.add(m)
            await db.flush()
            return m.id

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
