"""The tool context: who is acting and on what. It is passed to tools through the SDK's
RunContextWrapper and is NEVER shown to the model, so the model cannot be talked into acting as
another user or in another project (ai-agents.md "The tool context")."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field


@dataclass(slots=True)
class AppContext:
    user_id: uuid.UUID
    project_id: uuid.UUID | None = None
    session_id: uuid.UUID | None = None
    agent_run_id: uuid.UUID | None = None
    mode: str = "ask"  # ask | discovery
    approved: list[str] = field(default_factory=list)  # fingerprints (gate.fingerprint) of actions the user approved this turn
    agent_mode: str | None = None  # normal | plan | auto when the user switched the agent on; None for a plain chat
    tool_results: list[str] = field(default_factory=list)  # for the output guardrail: numbers must trace here
    citations: list[dict] = field(default_factory=list)
    tool_log: list[dict] = field(default_factory=list)  # one entry per tool call: the trace (args, result, time) and the Thinking step
    plan: list[dict] = field(default_factory=list)  # the agent's own task list (update_plan), as last written
    emit: object | None = None  # async callable(kind, payload) into the running turn's event stream (set by the runner)
    send: object | None = None  # async callable(dict) to this user's socket (streaming)
    has_subject: bool = False
    trusted_context: list[str] = field(default_factory=list)  # the question + subject summary: numbers here are not 'invented'
    force_tool: bool = False  # set on a retry: the next model turn must call a tool (the SDK resets it to auto afterwards)
    extra_instructions: str = ""  # recalled memory + subject summary, appended to the system instructions
