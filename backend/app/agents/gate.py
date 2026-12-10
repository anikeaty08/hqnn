"""The permission gate for the chat agent (the "Agent" switch and its three modes).

    plan    the agent researches with read tools and writes a task list; it is never given an action tool
    normal  every action waits for the user's approval, shown as a card in the conversation
    auto    actions run without asking

Read tools are never gated. Enforcement is here, in code, so a prompt cannot talk the agent past it."""

from __future__ import annotations

import json

AGENT_MODES = ("normal", "plan", "auto")
ACTION_TOOLS = frozenset({"generate_candidates", "dock_molecules", "find_synthesis_route", "train_quantum_model", "sweep_quantum_model",
                          "save_to_project", "screen_molecules", "decide_molecule", "set_project_goal", "write_report", "run_workflow"})


def fingerprint(tool: str, args: dict) -> str:
    """What an approval covers: exactly this tool with exactly these arguments."""
    return tool + ":" + json.dumps(args, sort_keys=True, default=str)


def offered_actions(agent_mode: str | None) -> frozenset[str]:
    """The action tools the agent is even shown. A plain chat and plan mode get none: the tool does not exist for them."""
    return ACTION_TOOLS if agent_mode in ("normal", "auto") else frozenset()


def decide(agent_mode: str | None, tool: str, args: dict, approved: list[str]) -> str:
    """→ "run" or "ask". Unknown modes and anything not an action fail closed."""
    if tool not in ACTION_TOOLS:
        return "run"
    if agent_mode == "auto":
        return "run"
    if agent_mode == "normal" and fingerprint(tool, args) in approved:
        return "run"
    return "ask"
