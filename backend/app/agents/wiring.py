"""How an agent is put together on the OpenAI Agents SDK (diagram agent-design; ai-agents.md).

    Agent(name, instructions, model="<openai model>", model_settings, tools,
          input_guardrails, output_guardrails, output_type, hooks)

Models come from the OpenAI API; the key is read from OPENAI_API_KEY (never committed).
The SDK owns the call-model → run-tools → repeat loop (`max_turns` caps it); we do not hand-write it.
Tracing upload to OpenAI is disabled so conversation data is not sent to the trace service.

The SDK is imported lazily so the API/worker start without it when it is not needed."""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.agents import guardrails, instructions
from app.agents.catalog import ask_tool_names
from app.agents.context import AppContext
from app.agents.tool_impl import safe_call
from app.config import get_settings

log = logging.getLogger(__name__)
_configured = False


class Citation(BaseModel):
    kind: Literal["literature", "web", "platform"]
    id: str
    title: str = ""
    url: str | None = None


class AskAnswer(BaseModel):
    """Typed output: the UI renders citations and the confidence chip from fields, never by parsing prose."""

    text: str = Field(description="The answer. Every number must come from a tool result.")
    citations: list[Citation] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"


class PlannerChoice(BaseModel):
    playbook: Literal["screen", "optimise", "dock", "explain", "report"]
    rationale: str
    seed_smiles: str | None = None
    pdb_id: str | None = None
    property: str | None = None
    query: str | None = None
    top_k: int | None = Field(default=None, ge=1, le=100)
    missing: list[str] = Field(default_factory=list, description="Required parameters the context does not provide")


def configure_sdk() -> None:
    """Once per process: configure the OpenAI client from OPENAI_API_KEY and disable trace upload."""
    global _configured
    if _configured:
        return
    from agents import set_default_openai_key, set_tracing_disabled

    key = get_settings().openai_api_key
    if key:
        set_default_openai_key(key)
        import os

        os.environ.setdefault("OPENAI_API_KEY", key)  # LiteLLM-based helpers (relevance, mem0) read the environment
    set_tracing_disabled(True)
    _configured = True


def model() -> Any:
    return get_settings().openai_model


def _text_of_input(inp: Any) -> str:
    if isinstance(inp, str):
        return inp
    if isinstance(inp, list):
        for it in reversed(inp):
            if isinstance(it, dict) and it.get("role") == "user":
                c = it.get("content")
                return c if isinstance(c, str) else " ".join(p.get("text", "") for p in c if isinstance(p, dict))
    return ""


def build_tools() -> list[Any]:
    """Read-only tools as SDK function tools. Ask AI is given only these: a write tool does not exist
    in its toolset (checked against the catalogue below)."""
    from app.agents.sdk_tools import TOOLS

    assert {t.name for t in TOOLS} == set(ask_tool_names()), "the SDK toolset must match the read-only catalogue exactly"
    return list(TOOLS)


def build_hooks(emit) -> Any:
    """Lifecycle → events: chat.started, chat.tool_call, chat.tool_result. `emit(kind, payload)` is async."""
    from agents import AgentHooks

    class Hooks(AgentHooks):
        async def on_start(self, context, agent) -> None:
            await emit("chat.started", {})

        async def on_tool_start(self, context, agent, tool) -> None:
            await emit("chat.tool_call", {"tool": tool.name})
            log.info("tool_start", extra={"user_id": str(context.context.user_id)})

        async def on_tool_end(self, context, agent, tool, result) -> None:
            await emit("chat.tool_result", {"tool": tool.name})

    return Hooks()


def build_guardrails() -> tuple[list[Any], list[Any]]:
    from agents import GuardrailFunctionOutput, RunContextWrapper, input_guardrail, output_guardrail

    @input_guardrail(name="relevance_and_injection")
    async def input_gr(ctx: RunContextWrapper[AppContext], agent, inp) -> GuardrailFunctionOutput:
        # Relevance was already settled before the run (keyword pre-check, then the model); here only injection trips.
        v = guardrails.classify_request(_text_of_input(inp), ctx.context.has_subject)
        return GuardrailFunctionOutput(output_info=v, tripwire_triggered=v.injection)

    @output_guardrail(name="numbers_traceable")
    async def output_gr(ctx: RunContextWrapper[AppContext], agent, output: AskAnswer) -> GuardrailFunctionOutput:
        v = guardrails.check_output(output.text, ctx.context.tool_results, ctx.context.trusted_context)
        return GuardrailFunctionOutput(output_info=v, tripwire_triggered=not v.ok)

    return [input_gr], [output_gr]


def build_ask_agent(emit, force_tool: bool = False, agent_mode: str | None = None) -> Any:
    # include_usage=True matters: a streamed model call reports no token counts unless asked, and the
    # usage meter, the daily cap and any subscription allowance are all built on those counts.
    configure_sdk()
    from agents import Agent, ModelSettings, RunContextWrapper

    ins, outs = build_guardrails()

    mode_text = {"normal": instructions.AGENT_NORMAL, "auto": instructions.AGENT_AUTO, "plan": instructions.AGENT_PLAN}.get(agent_mode or "", "")
    tools = build_tools()
    if agent_mode in ("normal", "auto", "plan"):
        from app.agents.agent_tools import ACTION_TOOLS, ASK_TOOLS

        tools = [*tools, *ASK_TOOLS]
    if agent_mode in ("normal", "auto"):
        tools = [*tools, *ACTION_TOOLS]  # offered only in these modes: in plan mode and plain chat the action tools do not exist

    def dynamic_instructions(ctx: RunContextWrapper[AppContext], agent) -> str:
        return instructions.ASK + mode_text + ctx.context.extra_instructions

    return Agent[AppContext](
        name="Agent" if agent_mode else "Ask", instructions=dynamic_instructions, tools=tools, model=model(), model_settings=ModelSettings(temperature=0.2, include_usage=True, tool_choice="required" if force_tool else None),
        input_guardrails=ins, output_guardrails=outs, output_type=AskAnswer, hooks=build_hooks(emit),
    )  # fmt: skip


# Research the planner may do before choosing a playbook: literature, the target, what is known to bind it,
# and the project's own state. All read-only; the plan it returns still waits for the user's approval.
PLANNER_TOOLS = ("search_literature", "pubmed_search", "lookup_pubchem", "uniprot_target", "chembl_bioactivity", "pdb_structures",
                 "get_project_overview", "search_project_knowledge")


def build_planner_agent() -> Any:
    """Discovery's planning agent: read-only research tools, typed output. It cannot start anything;
    the platform composes the plan from the chosen playbook and the user approves it."""
    configure_sdk()
    from agents import Agent, ModelSettings, RunContextWrapper

    ins, _ = build_guardrails()
    tools = [t for t in build_tools() if t.name in PLANNER_TOOLS]

    def dynamic_instructions(ctx: RunContextWrapper[AppContext], agent) -> str:
        return instructions.DISCOVERY_PLANNER + ctx.context.extra_instructions  # the project's instructions and knowledge

    return Agent[AppContext](name="Discovery planner", instructions=dynamic_instructions, model=model(), model_settings=ModelSettings(temperature=0.2, include_usage=True),
                             tools=tools, input_guardrails=ins, output_type=PlannerChoice)  # fmt: skip
