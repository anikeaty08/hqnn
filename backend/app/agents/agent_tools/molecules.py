"""Tools on the project's molecules."""

# NOTE: deliberately no `from __future__ import annotations` (the Agents SDK resolves type hints from these modules).

from typing import Optional

from agents import RunContextWrapper, function_tool

from app.agents.agent_tools.gated import _dump, act_call
from app.agents.context import AppContext


@function_tool
async def save_to_project(ctx: RunContextWrapper[AppContext], smiles: list[str], stage: str = "shortlisted") -> str:
    """Save molecules to the current project and set their stage on the Discovery Board.

    Args:
        smiles: SMILES of the molecules to save (max 50).
        stage: One of new, screened, shortlisted, docked, lead.
    """
    return _dump(await act_call(ctx.context, "save_to_project", {"smiles": smiles, "stage": stage}))


@function_tool
async def screen_molecules(ctx: RunContextWrapper[AppContext], smiles: list[str], constraints: Optional[str] = None) -> str:
    """Screen a short list of molecules (up to 100) against a constraint set now, and save them to the project as screened. Use the Batch Screening page for big libraries.

    Args:
        smiles: SMILES of the molecules to screen.
        constraints: Constraint set name: "Oral drug" (default), "Drug-like", "CNS-active", or one of the project's own.
    """
    return _dump(await act_call(ctx.context, "screen_molecules", {"smiles": smiles, "constraints": constraints}))


@function_tool
async def decide_molecule(ctx: RunContextWrapper[AppContext], smiles: str, decision: str, reason: str) -> str:
    """Record that the team keeps or drops a molecule, with the reason. Only when the user has made that call.

    Args:
        smiles: The molecule.
        decision: "keep" or "drop".
        reason: Why, in one or two sentences, from the user or from tool results.
    """
    return _dump(await act_call(ctx.context, "decide_molecule", {"smiles": smiles, "decision": decision, "reason": reason}))
