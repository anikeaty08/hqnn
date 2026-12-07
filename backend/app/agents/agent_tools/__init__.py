"""The chat agent's action tools as SDK function tools, behind the permission gate (gate.py).

In "normal" mode a call that is not yet approved does not run: it raises an approval card for the user and tells
the model to stop and wait. In "auto" mode it runs. In plan mode and plain chat these tools are not offered at all."""

# NOTE: deliberately no `from __future__ import annotations` (the Agents SDK resolves type hints from these modules).

from agents import RunContextWrapper, function_tool

from app.agents.agent_tools.gated import TITLES, _dump, act_call, ask
from app.agents.agent_tools.jobs import dock_molecules, find_synthesis_route, generate_candidates, sweep_quantum_model, train_quantum_model
from app.agents.agent_tools.molecules import decide_molecule, save_to_project, screen_molecules
from app.agents.agent_tools.project import set_project_goal, write_report
from app.agents.agent_tools.workflow import run_workflow
from app.agents.context import AppContext


@function_tool
async def ask_user(ctx: RunContextWrapper[AppContext], question: str, options: list[str]) -> str:
    """Ask the user one short question with 2-4 tappable answers when something that matters is missing or ambiguous. Then stop and wait.

    Args:
        question: One short question.
        options: 2 to 4 short answers the user can tap, most sensible first. Put what each means in the answer, e.g. "Oral drug: MW under 500, LogP under 5".
    """
    return _dump(await ask(ctx.context, question, options))


ASK_TOOLS = [ask_user]
ACTION_TOOLS = [generate_candidates, dock_molecules, find_synthesis_route, train_quantum_model, sweep_quantum_model,
                save_to_project, screen_molecules, decide_molecule, set_project_goal, write_report, run_workflow]
__all__ = ["ACTION_TOOLS", "ASK_TOOLS", "TITLES", "act_call", "ask"]
