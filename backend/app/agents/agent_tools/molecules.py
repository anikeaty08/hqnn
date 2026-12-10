"""Tools on the project's molecules."""

# NOTE: deliberately no `from __future__ import annotations` (app.agents.tooling reads the type hints from these modules).

from typing import Optional

from app.agents.tooling import RunContextWrapper, function_tool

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
async def screen_molecules(ctx: RunContextWrapper[AppContext], smiles: Optional[list[str]] = None, constraints: Optional[str] = None, stage: Optional[str] = None, offset: int = 0) -> str:
    """Screen molecules against a constraint set now and mark them screened. Give up to 100 SMILES, or leave smiles out and name a `stage` to screen the project's own molecules (for example "new" after a generation job): 100 per call, and the reply says what remains and the offset to continue from.

    Args:
        smiles: SMILES of the molecules to screen (optional when stage is given).
        constraints: Constraint set name: "Oral drug" (default), "Drug-like", "CNS-active", or one of the project's own.
        stage: Screen the project's molecules at this stage: new, screened, shortlisted, docked or lead.
        offset: With stage: how many of that stage to skip (continue where the last call stopped).
    """
    return _dump(await act_call(ctx.context, "screen_molecules", {"smiles": smiles, "constraints": constraints, "stage": stage, "offset": offset}))


@function_tool
async def decide_molecule(ctx: RunContextWrapper[AppContext], smiles: str, decision: str, reason: str) -> str:
    """Record that the team keeps or drops a molecule, with the reason. Only when the user has made that call.

    Args:
        smiles: The molecule.
        decision: "keep" or "drop".
        reason: Why, in one or two sentences, from the user or from tool results.
    """
    return _dump(await act_call(ctx.context, "decide_molecule", {"smiles": smiles, "decision": decision, "reason": reason}))
