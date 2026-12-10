"""Tools on the project itself: goal and reports."""

# NOTE: deliberately no `from __future__ import annotations` (app.agents.tooling reads the type hints from these modules).

from typing import Optional

from app.agents.tooling import RunContextWrapper, function_tool
from pydantic import BaseModel

from app.agents.agent_tools.gated import _dump, act_call
from app.agents.context import AppContext


class Finding(BaseModel):
    summary: str
    tool: Optional[str] = None
    facts: Optional[list[str]] = None  # short "name: value" strings
    source: Optional[str] = None


def _finding(f: "Finding") -> dict:
    facts = {}
    for item in f.facts or []:
        k, _, v = item.partition(":")
        facts[k.strip() or "value"] = v.strip() if v else k.strip()
    return {"summary": f.summary, "tool": f.tool, "facts": facts, "source": f.source}


@function_tool
async def write_report(ctx: RunContextWrapper[AppContext], title: str, summary: str, findings: list[Finding]) -> str:
    """Write a PDF report of what this conversation found, saved to the project. Use only numbers and facts that tool results in this conversation gave.

    Args:
        title: Report title.
        summary: A short narrative of the goal and the outcome.
        findings: One entry per result worth recording: a one-line summary, the tool it came from, and key facts as short strings.
    """
    return _dump(await act_call(ctx.context, "write_report", {"title": title, "summary": summary, "findings": [_finding(f) for f in findings]}))


@function_tool
async def set_project_goal(ctx: RunContextWrapper[AppContext], goal: str) -> str:
    """Write the project's goal (what the team is looking for). Use the user's own words.

    Args:
        goal: One or two sentences.
    """
    return _dump(await act_call(ctx.context, "set_project_goal", {"goal": goal}))
