"""Tools that start jobs."""

# NOTE: deliberately no `from __future__ import annotations` (app.agents.tooling reads the type hints from these modules).

from typing import Optional

from app.agents.tooling import RunContextWrapper, function_tool

from app.agents.agent_tools.gated import _dump, act_call
from app.agents.context import AppContext


@function_tool
async def generate_candidates(ctx: RunContextWrapper[AppContext], seed_smiles: Optional[str] = None, scaffold_smiles: Optional[str] = None,
                              constraint_set_id: Optional[str] = None, count: int = 100, rounds: int = 5, constraints: Optional[str] = None) -> str:
    """Start a candidate generation job: new molecules around a seed, a kept scaffold, or from scratch when neither is given, scored against the project's constraints. Returns a job id at once.

    Args:
        seed_smiles: SMILES of the molecule to generate analogues of.
        scaffold_smiles: SMILES of a core to keep while varying the rest (use instead of a seed).
        constraint_set_id: Optional constraint set id (rarely needed; prefer `constraints`).
        constraints: Name of the constraint set to score against: "Oral drug" (default), "Drug-like", "CNS-active", or one of the project's own. Ask the user if the choice matters.
        count: How many candidates to aim for (max 500).
        rounds: Design rounds (max 10).
    """
    return _dump(await act_call(ctx.context, "generate_candidates", {"seed_smiles": seed_smiles, "scaffold_smiles": scaffold_smiles, "constraint_set_id": constraint_set_id, "constraints": constraints, "count": count, "rounds": rounds}))


@function_tool
async def dock_molecules(ctx: RunContextWrapper[AppContext], pdb_id: str, smiles: Optional[list[str]] = None, stage: str = "shortlisted", top_k: int = 5) -> str:
    """Dock molecules into a protein structure with AutoDock Vina. Returns a job id at once.

    Args:
        pdb_id: The 4-character PDB id of the target structure.
        smiles: Molecules to dock; omit to dock the project's molecules at `stage`.
        stage: Project stage to take molecules from when smiles is omitted.
        top_k: At most this many molecules (max 20).
    """
    return _dump(await act_call(ctx.context, "dock_molecules", {"pdb_id": pdb_id, "smiles": smiles, "stage": stage, "top_k": top_k}))


@function_tool
async def find_synthesis_route(ctx: RunContextWrapper[AppContext], smiles: str, time_limit: int = 120) -> str:
    """Search for a synthesis route from purchasable building blocks ("can it be made?"). Returns a job id at once.

    Args:
        smiles: The molecule to make.
        time_limit: Search seconds (15-600).
    """
    return _dump(await act_call(ctx.context, "find_synthesis_route", {"smiles": smiles, "time_limit": time_limit}))


@function_tool
async def train_quantum_model(ctx: RunContextWrapper[AppContext], property_key: str, qubits: int = 4, layers: int = 2, epochs: int = 20) -> str:
    """Train a quantum model (on a simulator) and a classical baseline for one property, side by side. Returns a job id at once.

    Args:
        property_key: The property to learn, e.g. "logS" or "herg"; ask the user if unsure.
        qubits: Circuit width (1-12).
        layers: Circuit depth (1-16).
        epochs: Training epochs (1-300).
    """
    return _dump(await act_call(ctx.context, "train_quantum_model", {"property_key": property_key, "qubits": qubits, "layers": layers, "epochs": epochs}))


@function_tool
async def sweep_quantum_model(ctx: RunContextWrapper[AppContext], property_key: str, varying: str, values: list[str], seeds: int = 3, epochs: int = 20) -> str:
    """Compare several settings of the quantum model with several random seeds each. Queues many jobs.

    Args:
        property_key: The property to learn.
        varying: What to vary: "qubits", "layers", "noise_p", "train_fraction", "feature_map" or "entanglement".
        values: The values to try, e.g. ["2", "4", "6"].
        seeds: Random seeds per value (1-5); 3 or more makes the comparison trustworthy.
        epochs: Training epochs per run (1-100).
    """
    return _dump(await act_call(ctx.context, "sweep_quantum_model", {"property_key": property_key, "varying": varying, "values": values, "seeds": seeds, "epochs": epochs}))
