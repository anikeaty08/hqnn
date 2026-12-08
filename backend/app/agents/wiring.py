"""What the agent returns, and the tool list it is built from.

The loop itself is the LangGraph graph in `app/agents/graph/`; this module holds the typed answer the UI renders
(citations and the confidence chip come from fields, never from parsing prose) and the read-only tool set."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.agents.catalog import ask_tool_names
from app.agents.tooling import Tool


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


def build_tools() -> list[Tool]:
    """The read-only tools. A plain chat is given only these: a write tool does not exist in its toolset (checked
    against the catalogue)."""
    from app.agents.sdk_tools import TOOLS

    assert {t.name for t in TOOLS} == set(ask_tool_names()), "the toolset must match the read-only catalogue exactly"
    return list(TOOLS)
