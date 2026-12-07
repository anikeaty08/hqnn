"""The chat agent's action tools: plain async functions over the same services the website uses, so the
agent has no special path (it starts a generation or a docking job exactly as a user would). Each opens its
own short transaction. Jobs return at once with a job id; the conversation continues when the job finishes."""

from app.agents.actions.common import _constraint_set
from app.agents.actions.jobs import dock_molecules, find_synthesis_route, generate_candidates, sweep_quantum_model, train_quantum_model
from app.agents.actions.molecules import decide_molecule, save_to_project, screen_molecules
from app.agents.actions.project import set_project_goal, write_report
from app.agents.actions.workflow import run_workflow

ACTIONS = {f.__name__: f for f in (generate_candidates, dock_molecules, find_synthesis_route, train_quantum_model, sweep_quantum_model,
                                   save_to_project, screen_molecules, decide_molecule, set_project_goal, write_report, run_workflow)}
__all__ = ["ACTIONS", "_constraint_set", *ACTIONS]
