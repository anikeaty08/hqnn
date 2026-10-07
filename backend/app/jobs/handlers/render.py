"""Render job (heavy queue, GPU Spot): an HD still and a turntable video → S3.

Frames render in batches of 24 and the finished-frame list is checkpointed, so a Spot reclaim costs
one batch (jobs.md "renders checkpoint every frame batch")."""

from __future__ import annotations

import asyncio
import tempfile
import uuid
from pathlib import Path

from sqlalchemy import select

from app.chem import conformer
from app.core.db import session_scope
from app.jobs.runner import JobContext, handles
from app.models.core import Molecule
from app.models.jobs import DockingRun, Render
from app.render import pipeline, scene as sc
from app.services.molecules import MoleculeService


async def build_scene(ctx: JobContext) -> sc.Scene:
    mid = uuid.UUID(ctx.payload["molecule_id"])
    async with session_scope() as db:
        smiles = (await db.execute(select(Molecule.canonical_smiles).where(Molecule.id == mid))).scalar_one()
        dock = None
        if ctx.payload.get("docking_run_id"):
            dock = (await db.execute(select(DockingRun).where(DockingRun.id == uuid.UUID(ctx.payload["docking_run_id"])))).scalar_one_or_none()
    if dock and dock.pose_uri:
        from rdkit import Chem

        from app.clients.rcsb import fetch_pdb
        from app.clients.storage import key_from_uri
        from app.docking import prep

        pose = Chem.MolFromPDBBlock((await ctx.storage.get(key_from_uri(dock.pose_uri))).decode(), removeHs=False)
        if pose is not None and pose.GetNumConformers():
            scene = sc.from_mol(pose, smiles)
            import numpy as np

            xyz = np.array([[p.x, p.y, p.z] for p in (pose.GetConformer().GetAtomPosition(i) for i in range(pose.GetNumAtoms()))])
            return sc.with_pocket(scene, sc.pocket_around(xyz, prep.parse_pdb(await fetch_pdb(dock.pdb_id))))
    return sc.from_mol(conformer.embed(smiles), smiles)


@handles("render")
async def run(ctx: JobContext) -> dict:
    s = pipeline.RenderSettings(ctx.payload.get("resolution", 1080), ctx.payload.get("samples", 128), ctx.payload.get("frames", 120) or 120)
    exe = pipeline.blender_executable()
    scene = await build_scene(ctx)
    ck = await ctx.load_checkpoint() or {"still": False, "frames": []}
    prefix = f"renders/{ctx.job_id}"
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        (work / "scene.json").write_text(scene.to_json())
        out = work / "out"
        out.mkdir()
        # restore frames rendered before a reclaim
        for f in ck["frames"]:
            (out / f"frame_{f:04d}.png").write_bytes(await ctx.storage.get(f"{prefix}/frames/frame_{f:04d}.png"))
        still_uri = None
        if not ck["still"]:
            await asyncio.to_thread(pipeline.run, pipeline.blender_command(exe, work / "scene.json", out, s, still=True), 1800)
            still_uri = await ctx.storage.put(f"{prefix}/still.png", (out / "still.png").read_bytes(), "image/png")
            ck["still"] = True
            await ctx.save_checkpoint(ck)
        await ctx.progress(10.0)
        video_uri = None
        if ctx.payload.get("turntable", True):
            for a, b in pipeline.frame_batches(s.frames, pipeline.FRAME_BATCH, set(ck["frames"])):
                await ctx.raise_if_cancelled()
                await asyncio.to_thread(pipeline.run, pipeline.blender_command(exe, work / "scene.json", out, s, start=a, end=b), 3600)
                for f in range(a, b + 1):
                    await ctx.storage.put(f"{prefix}/frames/frame_{f:04d}.png", (out / f"frame_{f:04d}.png").read_bytes(), "image/png")
                    ck["frames"].append(f)
                await ctx.save_checkpoint(ck)
                await ctx.progress(10.0 + 80.0 * len(ck["frames"]) / s.frames, {"frames": len(ck["frames"]), "total": s.frames})
            video = work / "turntable.mp4"
            await asyncio.to_thread(pipeline.run, pipeline.ffmpeg_command(out, video), 900)
            video_uri = await ctx.storage.put(f"{prefix}/turntable.mp4", video.read_bytes(), "video/mp4")
    async with session_scope() as db:
        r = (await db.execute(select(Render).where(Render.job_id == ctx.job_id))).scalar_one()
        r.still_uri = still_uri or r.still_uri or await _existing(ctx, f"{prefix}/still.png")
        r.video_uri = video_uri or r.video_uri
        if ctx.project_id:
            await MoleculeService(db).get(uuid.UUID(ctx.payload["molecule_id"]))
    return {"still": r.still_uri, "video": r.video_uri, "result_url": f"/render/{r.id}"}


async def _existing(ctx: JobContext, key: str) -> str | None:
    return ctx.storage.uri(key) if await ctx.storage.exists(key) else None
