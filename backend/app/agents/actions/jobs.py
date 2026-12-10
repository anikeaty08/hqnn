"""Actions that start a job: generate, dock, find a synthesis route, train, sweep."""

from __future__ import annotations

from app.agents.actions.common import _constraint_set, _key, _molecule_ids, _project
from app.agents.context import AppContext
from app.core.db import session_scope
from app.core.deps import require_project
from app.core.errors import Invalid


async def generate_candidates(ctx: AppContext, seed_smiles: str | None = None, scaffold_smiles: str | None = None, constraint_set_id: str | None = None,
                              count: int = 100, rounds: int = 5, constraints: str | None = None) -> dict:
    from app.services.generation import GenerationRequest, GenerationService

    pid = _project(ctx)
    args = {"seed_smiles": seed_smiles, "scaffold_smiles": scaffold_smiles, "constraint_set_id": constraint_set_id, "constraints": constraints, "count": count, "rounds": rounds}
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
        cs, cs_name = await _constraint_set(db, ctx, pid, constraint_set_id, constraints)
        req = GenerationRequest(pid, cs, "scaffold" if scaffold_smiles else "seed" if seed_smiles else "scratch", None, seed_smiles, scaffold_smiles, count=max(1, min(int(count), 500)), rounds=max(1, min(int(rounds), 10)))
        _, job = await GenerationService(db).start(ctx.user_id, req, idempotency_key=_key(ctx, "generate_candidates", args))
        return {"status": "started", "job_id": str(job.id), "what": "generating candidate molecules", "constraints": cs_name, "count": req.count, "rounds": req.rounds,
                     "next": "tell the user it started, which constraints it uses, and that you will continue when it finishes; then read it with get_job_result"}


async def dock_molecules(ctx: AppContext, pdb_id: str, smiles: list[str] | None = None, stage: str = "shortlisted", top_k: int = 5) -> dict:
    from app.services.docking import DockingService

    pid = _project(ctx)
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
        ids = await _molecule_ids(db, ctx, smiles, stage, max(1, min(int(top_k), 20)))
        if not ids:
            raise Invalid(f"no molecules to dock: none given and none at the '{stage}' stage")
        job = await DockingService(db).start_many(ctx.user_id, pid, ids, pdb_id.upper(), None)
        return {"status": "started", "job_id": str(job.id), "what": f"docking {len(ids)} molecules into {pdb_id.upper()}", "n_ligands": len(ids)}


async def find_synthesis_route(ctx: AppContext, smiles: str, time_limit: int = 120) -> dict:
    """Search for a way to make one molecule from purchasable building blocks."""
    from rdkit import Chem

    from app.services.jobs import JobService

    pid = _project(ctx)
    mol = Chem.MolFromSmiles(smiles or "")
    if mol is None:
        raise Invalid("give one valid SMILES")
    payload = {"smiles": Chem.MolToSmiles(mol), "time_limit": max(15, min(int(time_limit), 600))}
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
        job = await JobService(db).create(ctx.user_id, "retrosynthesis", payload, project_id=pid, idempotency_key=_key(ctx, "find_synthesis_route", payload))
        return {"status": "started", "job_id": str(job.id), "what": "searching for a synthesis route"}


async def train_quantum_model(ctx: AppContext, property_key: str, qubits: int = 4, layers: int = 2, epochs: int = 20) -> dict:
    """Train a quantum model (simulated) and its classical baseline for one property. Returns a job id at once."""
    from app.services.quantum import LabConfig, QuantumService

    pid = _project(ctx)
    cfg = LabConfig(property_key=property_key, qubits=max(1, min(int(qubits), 12)), layers=max(1, min(int(layers), 16)), epochs=max(1, min(int(epochs), 300)), backend="simulator", focus=True)
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
        run, job = await QuantumService(db).start(ctx.user_id, pid, cfg)
        return {"status": "started", "job_id": str(job.id), "run_id": str(run.id), "what": f"training a {cfg.qubits}-qubit model for {property_key}",
                "next": "tell the user it started and that you will compare the quantum and classical results when it finishes"}


async def sweep_quantum_model(ctx: AppContext, property_key: str, varying: str, values: list[str], seeds: int = 3, epochs: int = 20) -> dict:
    """Train several settings with several seeds each, to compare quantum and classical honestly."""
    from app.services.quantum import LabConfig, QuantumService

    pid = _project(ctx)
    base = LabConfig(property_key=property_key, qubits=4, layers=2, epochs=max(1, min(int(epochs), 100)), backend="simulator", focus=True)
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
        out = await QuantumService(db).create_sweep(ctx.user_id, pid, base, varying, list(values), max(1, min(int(seeds), 5)))
        return {"status": "started", "sweep_id": out["sweep_id"], "n_runs": out["n_runs"], "what": f"sweeping {varying} for {property_key}",
                "next": "say how many runs were queued; they run one at a time, and results appear in the project's Results"}
