"""Docking job: checkpoints every ligand (jobs.md "Long jobs and Spot")."""

from __future__ import annotations

import asyncio
import json
import uuid

from sqlalchemy import select

from app.clients.rcsb import fetch_ligand_smiles, fetch_pdb
from app.core.db import session_scope
from app.docking import prep
from app.docking.vina import PreparedReceptor, native_ligand, redock_check
from app.jobs.runner import JobContext, handles
from app.models.core import Molecule
from app.models.jobs import DockingRun
from app.services.molecules import MoleculeService


@handles("docking")
async def run(ctx: JobContext) -> dict:
    pdb_id = ctx.payload["pdb_id"]
    mol_ids = [uuid.UUID(m) for m in ctx.payload["molecule_ids"]]
    pdb_text = await fetch_pdb(pdb_id)
    box = prep.find_box(pdb_text, ctx.payload.get("box"))
    ck = await ctx.load_checkpoint() or {"done": {}}
    results = ck["done"]
    receptor = None  # prepared on the first molecule that still needs docking, then reused for the rest
    for i, mid in enumerate(mol_ids):
        if str(mid) in results:
            continue  # finished before a reclaim
        await ctx.raise_if_cancelled()
        async with session_scope() as db:
            smiles = (await db.execute(select(Molecule.canonical_smiles).where(Molecule.id == mid))).scalar_one()
        if receptor is None:
            receptor = await asyncio.to_thread(PreparedReceptor, pdb_text, box)
            if "redock" not in ck:  # once per job: does this setup put the structure's own ligand back where it was?
                ck["redock"] = await _redock(receptor, pdb_text, box, max(24, ctx.payload.get("exhaustiveness", 8)))  # a flexible ligand needs a harder search than a screen does
                await ctx.storage.put(f"docking/{ctx.job_id}/redock.json", json.dumps(ck["redock"]).encode(), "application/json")
                await ctx.save_checkpoint(ck)
        res = await asyncio.to_thread(receptor.dock, smiles, ctx.payload.get("exhaustiveness", 8))
        key = f"docking/{ctx.job_id}/{mid}.pdb"
        uri = await ctx.storage.put(key, res.pose_pdb.encode(), "chemical/x-pdb")
        await ctx.storage.put(f"docking/{ctx.job_id}/{mid}.poses.json", json.dumps(res.poses).encode(), "application/json")
        await ctx.storage.put(f"docking/{ctx.job_id}/{mid}.sdf", res.pose_sdf.encode(), "chemical/x-mdl-sdfile")
        async with session_scope() as db:
            dr = (await db.execute(select(DockingRun).where(DockingRun.job_id == ctx.job_id, DockingRun.molecule_id == mid))).scalar_one_or_none()
            if dr is None:
                dr = DockingRun(job_id=ctx.job_id, molecule_id=mid, pdb_id=pdb_id)
                db.add(dr)
            dr.best_score, dr.pose_uri, dr.contacts, dr.box = res.best_score, uri, res.contacts, box
            if ctx.project_id:
                await MoleculeService(db).advance_if_earlier(ctx.project_id, mid, "docked")
        results[str(mid)] = {"score": res.best_score, "pose": key}
        await ctx.save_checkpoint(ck)
        await ctx.progress(100.0 * (i + 1) / len(mol_ids), {"docked": i + 1, "total": len(mol_ids), "best_score": res.best_score})
    best = min((r["score"] for r in results.values()), default=None)
    return {"best_score": best, "n_docked": len(results), "result_url": f"/docking/{ctx.job_id}"}


async def _redock(receptor: PreparedReceptor, pdb_text: str, box: dict, exhaustiveness: int) -> dict | None:
    """The redock check, never allowed to fail the job: it is a trust signal, not part of the result."""
    try:
        found = native_ligand(pdb_text, box)
        if found is None:
            return None
        smiles = await fetch_ligand_smiles(found[0])
        return await asyncio.to_thread(redock_check, receptor, pdb_text, box, lambda _name: smiles, exhaustiveness)
    except Exception:  # noqa: BLE001
        return None
