"""The agent as a LangGraph graph.

        ┌─────────────────────────────────────────────────────────────┐
        ▼                                                             │
    budget ──(tokens used up)──▶ END (paused: the server resumes it)  │
        │                                                             │
        ▼                                                             │
     model ──(asks for tools)──▶ tools ──▶ inbox ─────────────────────┤
        │                                                             │
        ▼                                                             │
     finish ──(task list not done)── nudge ───────────────────────────┘
        │
        ▼
       END

* `budget` runs before every model call, so a long run stops cleanly when the user's token allowance is
  used up (the state is kept; see `paused.py`) instead of failing half way.
* `model` is one streamed call. `tools` runs every requested tool through the same gate and the same
  functions the website uses. `inbox` picks up anything the user typed while the agent was working.
* `finish` is what makes it an agent: a reply that ends while the task list still has open items is not accepted
  (in auto mode); the agent is told to carry on, up to a few times. A message the user sent while the last answer
  was being written is picked up here too, so it is never lost.

Everything outside the graph (the model, the tools, the budget, the inbox) is passed in as `Run`, so the loop is
tested with a scripted model."""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, TypedDict

from app.agents.context import AppContext
from app.agents.graph.model import ModelFn
from app.agents.tooling import Tool
from app.core.errors import QuotaExceeded

log = logging.getLogger(__name__)

TOOL_RESULT_CHARS = 14_000  # what the model reads of one tool result; the full result is in the trace


class State(TypedDict, total=False):
    messages: list[dict]
    steps: int
    nudges: int
    usage_in: int
    usage_out: int
    final: str
    status: str  # running | done | paused | max_steps
    resume_at: str | None
    pause_reason: str


@dataclass
class Run:
    ctx: AppContext
    tools: dict[str, Tool]
    model: ModelFn
    emit: Callable[[str, dict], Awaitable[None]]  # events for the page: chat.tool_call, chat.plan, chat.job, chat.question ...
    on_token: Callable[[str], Awaitable[None]]
    system: str
    max_steps: int = 8
    max_nudges: int = 0  # 0 = accept the first reply that has no tool call (plain chat); auto mode sets this
    check_budget: Callable[[], Awaitable[None]] | None = None
    frees_at: Callable[[], Awaitable[datetime | None]] | None = None
    record_usage: Callable[[int, int], Awaitable[None]] | None = None
    pull_inbox: Callable[[], Awaitable[list[str]]] | None = None
    first_tool_choice: Any = None
    tool_choice: Any = field(default=None)  # set for the next model call only
    waiting_on_job: bool = False


def _open_items(plan: list[dict]) -> list[str]:
    return [str(i.get("text", "")) for i in plan if i.get("status") != "done"]


def build_graph(run: Run):
    from langgraph.graph import END, START, StateGraph

    async def budget(state: State) -> State:
        if run.check_budget is None:
            return {}
        try:
            await run.check_budget()
        except QuotaExceeded as exc:
            at = await run.frees_at() if run.frees_at else None
            return {"status": "paused", "resume_at": at.isoformat() if at else None, "pause_reason": exc.message}
        return {}

    def after_budget(state: State) -> str:
        return END if state.get("status") == "paused" else "model"

    async def model(state: State) -> State:
        steps = state.get("steps", 0) + 1
        if steps > run.max_steps:
            last = next((m["content"] for m in reversed(state["messages"]) if m["role"] == "assistant" and m.get("content")), "")
            note = "I ran out of steps before finishing. Here is where things stand; send a message and I will carry on."
            return {"status": "max_steps", "final": (last + "\n\n" if last else "") + note, "steps": steps}
        choice, run.tool_choice = run.tool_choice or run.first_tool_choice, None
        run.first_tool_choice = None
        reply = await run.model([{"role": "system", "content": run.system}, *state["messages"]], [t.spec() for t in run.tools.values()], choice, run.on_token)
        tin, tout = reply.get("usage", (0, 0))
        cached = min(int(reply.get("cached", 0) or 0), tin)
        if run.record_usage and (tin or tout):  # tokens read from the provider's cache count a tenth, as they cost a tenth
            await run.record_usage(tin - cached + cached // 10, tout)
        msg: dict[str, Any] = {"role": "assistant", "content": reply.get("content") or ""}
        calls = reply.get("tool_calls") or []
        if calls:
            msg["tool_calls"] = [{"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c.get("arguments") or "{}"}} for c in calls]
        return {"messages": [*state["messages"], msg], "steps": steps, "usage_in": state.get("usage_in", 0) + tin, "usage_out": state.get("usage_out", 0) + tout,
                "final": msg["content"] if not calls else state.get("final", "")}  # fmt: skip

    def after_model(state: State) -> str:
        if state.get("status") == "max_steps":
            return END
        return "tools" if state["messages"][-1].get("tool_calls") else "finish"

    async def tools(state: State) -> State:
        out = list(state["messages"])
        for call in state["messages"][-1]["tool_calls"]:
            fn = call["function"]
            name = fn["name"]
            tool = run.tools.get(name)
            await run.emit("chat.tool_call", {"tool": name})
            if tool is None:
                result = json.dumps({"error": "unknown_tool", "message": f"{name} is not a tool you have. Tools: {', '.join(sorted(run.tools))}"})
            else:
                try:
                    result = await tool.invoke(run.ctx, fn.get("arguments"))
                except Exception as exc:  # noqa: BLE001 - a failing tool is a result the agent reads and works around, not a crash
                    log.exception("tool %s failed", name)
                    result = json.dumps({"error": "tool_failed", "message": f"{type(exc).__name__}: {str(exc)[:300]}"})
            if '"job_id"' in result and name not in ("get_job_result",):
                run.waiting_on_job = True
            out.append({"role": "tool", "tool_call_id": call["id"], "content": result[:TOOL_RESULT_CHARS]})
        return {"messages": out}

    async def inbox(state: State) -> State:
        if run.pull_inbox is None:
            return {}
        said = await run.pull_inbox()
        if not said:
            return {}
        await run.emit("chat.steer", {"messages": said})
        note = "[The user wrote this while you were working. Take it into account; change the plan if it asks for that.]\n" + "\n".join(f"- {t}" for t in said)
        return {"messages": [*state["messages"], {"role": "user", "content": note}]}

    async def finish(state: State) -> State:
        said = await run.pull_inbox() if run.pull_inbox else []
        if said:  # the user wrote while the last answer was being written: it is not finished until that is dealt with
            await run.emit("chat.steer", {"messages": said})
            note = "[The user wrote this while you were answering. Deal with it now, then give your final answer.]\n" + "\n".join(f"- {t}" for t in said)
            return {"messages": [*state["messages"], {"role": "user", "content": note}], "status": "running"}
        open_items = _open_items(run.ctx.plan)
        if run.ctx.agent_mode == "auto" and open_items and state.get("nudges", 0) < run.max_nudges and not run.waiting_on_job:
            nudge = ("[System] Your task list still has unfinished items: " + "; ".join(open_items[:6]) +
                     ". Do the next one now, using your tools. Do not stop to ask permission, and do not describe what you will do: do it. "
                     "If something truly cannot be done, mark it done with a note saying why, then carry on with the rest.")  # fmt: skip
            return {"messages": [*state["messages"], {"role": "user", "content": nudge}], "nudges": state.get("nudges", 0) + 1, "status": "running"}
        return {"status": "done"}

    def after_finish(state: State) -> str:
        return "budget" if state.get("status") == "running" else END

    g = StateGraph(State)
    g.add_node("budget", budget)
    g.add_node("model", model)
    g.add_node("tools", tools)
    g.add_node("inbox", inbox)
    g.add_node("finish", finish)
    g.add_edge(START, "budget")
    g.add_conditional_edges("budget", after_budget, {"model": "model", END: END})
    g.add_conditional_edges("model", after_model, {"tools": "tools", "finish": "finish", END: END})
    g.add_edge("tools", "inbox")
    g.add_edge("inbox", "budget")
    g.add_conditional_edges("finish", after_finish, {"budget": "budget", END: END})
    return g.compile()


async def run_graph(run: Run, messages: list[dict]) -> State:
    """Run the agent to its end (done, out of steps, or paused for tokens) and return the final state."""
    graph = build_graph(run)
    state: State = {"messages": messages, "steps": 0, "nudges": 0, "usage_in": 0, "usage_out": 0, "final": "", "status": "running"}
    return await graph.ainvoke(state, config={"recursion_limit": 6 * run.max_steps + 30})
