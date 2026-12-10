"""The production `AskRunner`: runs the LangGraph agent and streams what it does to the chat.

`AskService` owns everything around a turn (guardrails, storing messages, memory); this owns the model loop. It
yields the same events as before: token, tool_call, plan, approval, question, job, usage, final, and a new one,
`paused`, for a run that stopped because the user's token allowance is used up."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Any

from app.agents import instructions
from app.agents.context import AppContext
from app.agents.graph.loop import Run, run_graph
from app.agents.graph.model import ModelFn, complete
from app.agents.session import AgentSession
from app.agents.tooling import Tool
from app.agents.wiring import AskAnswer, Citation, build_tools
from app.config import get_settings
from app.services import usage as usage_service

log = logging.getLogger(__name__)

_DONE = object()
MODE_TEXT = {"normal": instructions.AGENT_NORMAL, "auto": instructions.AGENT_AUTO, "plan": instructions.AGENT_PLAN}


def toolset(agent_mode: str | None) -> dict[str, Tool]:
    """The tools this chat is shown. Plain chat: read-only. Plan: read-only plus the question tool. Normal: everything, actions
    behind approval. Auto: everything, actions run, and no question tool (it decides, and says what it assumed)."""
    tools = list(build_tools())
    if agent_mode in ("normal", "auto", "plan"):
        from app.agents.agent_tools import ACTION_TOOLS, ASK_TOOLS

        if agent_mode != "auto":
            tools += ASK_TOOLS
        if agent_mode in ("normal", "auto"):
            tools += ACTION_TOOLS  # in plan mode and plain chat the action tools do not exist
    return {t.name: t for t in tools}


class LangGraphRunner:
    records_usage = True  # every model call is recorded as it happens, so a long run is counted against the allowance while it runs

    def __init__(self, model: ModelFn | None = None):
        self.model = model or complete

    async def stream(self, ctx: AppContext, session: AgentSession, user_text: str, stricter: bool) -> AsyncIterator[tuple[str, Any]]:
        from app.agents.ask import wants_a_plan
        from app.agents.progress import pull_inbox
        from app.agents import guardrails

        s = get_settings()
        queue: asyncio.Queue = asyncio.Queue()

        async def emit(kind: str, payload: dict) -> None:
            await queue.put((kind, payload))

        async def on_token(piece: str) -> None:
            await queue.put(("token", piece))

        ctx.emit = emit  # tools (update_plan, the permission gate, job starts) push events into this turn's stream
        agentic = ctx.agent_mode in ("normal", "auto")
        first_plan = ctx.agent_mode == "plan" and not ctx.plan and wants_a_plan(user_text)
        if stricter:
            ctx.extra_instructions += "\n\n" + guardrails.STRICT_RETRY
        forced = {"type": "function", "function": {"name": "update_plan"}} if first_plan else ("required" if ctx.force_tool else None)
        sid = ctx.session_id

        async def record(tin: int, tout: int) -> None:
            await usage_service.record(ctx.user_id, "ask", s.openai_model, tin, tout, session_id=sid)

        async def pull() -> list[str]:
            return await pull_inbox(sid) if sid and agentic else []

        history = await session.get_items()
        messages = [*history, {"role": "user", "content": user_text}]
        run = Run(
            ctx=ctx, tools=toolset(ctx.agent_mode), model=self.model, emit=emit, on_token=on_token,
            system=instructions.ASK + MODE_TEXT.get(ctx.agent_mode or "", "") + ctx.extra_instructions,
            max_steps=s.agent_max_steps if agentic else s.ask_max_turns, max_nudges=s.agent_max_nudges if ctx.agent_mode == "auto" else 0,
            check_budget=lambda: usage_service.check_allowance(ctx.user_id), frees_at=lambda: usage_service.frees_at(ctx.user_id),
            record_usage=record, pull_inbox=pull, first_tool_choice=forced,
        )  # fmt: skip

        async def work() -> None:
            try:
                await queue.put(("_state", await run_graph(run, messages)))
            except BaseException as exc:  # noqa: BLE001 - handed to the consumer, which raises it in the turn
                await queue.put(("_error", exc))
            finally:
                await queue.put((_DONE, None))

        task = asyncio.create_task(work())
        state: dict = {}
        try:
            while True:
                kind, val = await queue.get()
                if kind is _DONE:
                    break
                if kind == "_error":
                    raise val
                if kind == "_state":
                    state = val
                elif kind == "chat.tool_call":
                    yield "tool_call", val
                elif kind == "chat.plan":
                    yield "plan", val["items"]
                elif kind == "chat.approval":
                    yield "approval", val
                elif kind == "chat.question":
                    yield "question", val
                elif kind == "chat.job":
                    yield "job", val
                elif kind == "token":
                    yield "token", val
        finally:
            if not task.done():
                task.cancel()
        yield "usage", (state.get("usage_in", 0), state.get("usage_out", 0))
        if state.get("status") == "paused":
            yield "paused", {"resume_at": state.get("resume_at"), "reason": state.get("pause_reason", "")}
            return
        cites = [Citation(kind=c["kind"], id=c["id"], title=c.get("title") or "", url=c.get("url")) for c in ctx.citations[:10] if c.get("kind") in ("literature", "web", "platform")]
        yield "final", AskAnswer(text=state.get("final") or "", citations=cites, confidence="medium")
