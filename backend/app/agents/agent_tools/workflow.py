"""The full workflow as one tool."""

# NOTE: deliberately no `from __future__ import annotations` (app.agents.tooling reads the type hints from these modules).

from typing import Optional

from app.agents.tooling import RunContextWrapper, function_tool

from app.agents.agent_tools.gated import _dump, act_call
from app.agents.context import AppContext


@function_tool
async def run_workflow(ctx: RunContextWrapper[AppContext], goal: Optional[str] = None, seed_name: Optional[str] = None, seed_smiles: Optional[str] = None,
                       target: Optional[str] = None, pdb_id: Optional[str] = None, constraints: Optional[str] = None, count: int = 100) -> str:
    """Run the whole discovery workflow on the server and report back in this chat: set the goal, generate molecules around a seed, check them, shortlist, dock, look for synthesis routes and record keep decisions. Use it when the user asks for the full workflow, or to "do everything". It runs even if they close the page. Start it once.

    Args:
        goal: What the project is looking for, if the project has no goal yet.
        seed_name: Name of a known molecule to build around (looked up in PubChem), e.g. a published inhibitor.
        seed_smiles: SMILES of the seed, if you already have it (preferred over the name).
        target: The protein or disease in words, used to find a structure to dock into when pdb_id is not given.
        pdb_id: The 4-character PDB id to dock into, if known.
        constraints: Constraint set name: "Oral drug", "Drug-like" or "CNS-active" (ask the user if it matters).
        count: How many candidates to aim for (10 to 300).
    """
    return _dump(await act_call(ctx.context, "run_workflow", {"goal": goal, "seed_name": seed_name, "seed_smiles": seed_smiles, "target": target, "pdb_id": pdb_id, "constraints": constraints, "count": count}))
