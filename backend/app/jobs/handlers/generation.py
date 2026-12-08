"""Generative Studio job: rounds of generate → validate → predict → score, funnel reported per round."""

from __future__ import annotations

import asyncio
import csv
import uuid
from pathlib import Path

from sqlalchemy import select

from app.generation.dedupe import best_per_molecule
from app.chem import constraints as cons
from app.chem import descriptors, similarity
from app.core.db import session_scope
from app.generation.loop import LoopSettings, run_loop
from app.generation.generator import ScaffoldGA
from app.ml.serving import catalog
from app.jobs.runner import JobCancelled, JobContext, handles
from app.models.core import Molecule, MoleculeLineage, Project
from app.models.jobs import GenerationCandidate, GenerationRun
from app.services.constraints import ConstraintService
from app.services.predictions import get_engine
from app.services.molecules import MoleculeService
from rdkit import Chem


def make_scorer(engine=None):
    """RDKit-computed values + the production model's predictions (with confidence and domain)."""
    from app.ml.errors import NoProductionModel

    eng = engine or get_engine()

    def score(smiles: list[str]) -> list[dict]:
        try:
            preds = eng.predict(smiles)
        except NoProductionModel:
            preds = [None] * len(smiles)
        out = []
        for s, p in zip(smiles, preds, strict=True):
            vals = dict(descriptors.compute(Chem.MolFromSmiles(s))["values"])
            conf, dom = 1.0, True
            if p is not None:
                vals.update({k: t.value for k, t in p.tasks.items()})
                conf = sum(t.confidence for t in p.tasks.values()) / max(len(p.tasks), 1)
                dom = p.in_domain
            out.append({"values": vals, "confidence": conf, "in_domain": dom})
        return out

    return score


def library_smiles() -> list[str]:
    with similarity.DATA.open() as f:
        return [r["smiles"] for r in csv.DictReader(f)]


@handles("generation")
async def run(ctx: JobContext) -> dict:
    loop = asyncio.get_running_loop()
    async with session_scope() as db:
        gr = (await db.execute(select(GenerationRun).where(GenerationRun.job_id == ctx.job_id))).scalar_one()
        rules = await ConstraintService(db).rules_of(gr.constraint_set_id)
        seed_smiles = None
        if gr.seed_molecule_id:
            seed_smiles = [(await db.execute(select(Molecule.canonical_smiles).where(Molecule.id == gr.seed_molecule_id))).scalar_one()]
        run_id, settings = gr.id, dict(gr.settings or {})
        mode = gr.start_mode
        spec = catalog.require_model((await db.execute(select(Project.default_model).where(Project.id == gr.project_id))).scalar_one_or_none())
        known = set((await db.execute(select(Molecule.inchikey))).scalars())

    def on_round(rec: dict) -> None:
        total = int(settings.get("rounds", 5))
        asyncio.run_coroutine_threadsafe(ctx.progress(100.0 * rec["round"] / total, rec), loop).result(timeout=60)

    def cancel() -> bool:
        return asyncio.run_coroutine_threadsafe(ctx.cancelled(), loop).result(timeout=30)

    result = await asyncio.to_thread(
        run_loop, rules, make_scorer(get_engine(spec.quantum)), LoopSettings(settings.get("count", 100), settings.get("rounds", 5), settings.get("keep", 20), settings.get("seed", 0)),
        seed_smiles, library_smiles(), ScaffoldGA(settings["scaffold_smiles"]) if mode == "scaffold" else None, known, on_round, cancel,
    )  # fmt: skip
    seed_mol_id = None
    async with session_scope() as db:
        mols = MoleculeService(db)
        id_by_smiles: dict[str, uuid.UUID] = {}
        n_passed = 0
        pairs = []
        for c in result.candidates:
            m = await mols.get_or_create(c.smiles)
            id_by_smiles[c.smiles] = m.id
            pairs.append((c, m.id))
        unique = best_per_molecule(pairs)
        base, number = await _naming(db, ctx.project_id, gr.seed_molecule_id, mode)
        for c, molecule_id in unique:
            already = c.inchikey in known
            novelty = _novelty(c.smiles, seed_smiles)
            db.add(GenerationCandidate(run_id=run_id, molecule_id=molecule_id, round_number=c.round_number, score=c.adjusted_score, passed_hard=c.passed_hard, novelty=novelty,
                                       already_known=already, confidence=c.confidence, in_domain=c.in_domain))  # fmt: skip
            if c.passed_hard:
                n_passed += 1
                if ctx.project_id:
                    number += 1
                    await mols.add_to_project(ctx.project_id, molecule_id, ctx.owner_id, label=f"{base} analog {number}")
        if seed_smiles:
            seed_mol_id = (await mols.get_or_create(seed_smiles[0])).id
        # lineage: generic edges so "what changed from my seed?" works across runs and workflows
        for parent, child, rnd in result.lineage:
            pid = id_by_smiles.get(parent) or seed_mol_id
            cid = id_by_smiles.get(child)
            if pid and cid and pid != cid:
                db.add(MoleculeLineage(parent_molecule_id=pid, child_molecule_id=cid, produced_by_kind="generation", produced_by_id=run_id, round_number=rnd))
    if await ctx.cancelled():
        raise JobCancelled
    return {"n_candidates": len(unique), "n_passed": n_passed, "funnel": result.funnel, "stopped_because": result.stopped_because,
            "result_url": f"/generation/{run_id}"}  # fmt: skip


async def project_subject(db, project_id) -> str:
    """The project's target name if it has one (BACE-1), else its own name."""
    from app.models.core import Project, Target

    target = (await db.execute(select(Target.name).where(Target.project_id == project_id).order_by(Target.created_at).limit(1))).scalar_one_or_none()
    if target:
        return target.strip()[:60]
    return ((await db.execute(select(Project.name).where(Project.id == project_id))).scalar_one_or_none() or "").strip()[:60]


async def _naming(db, project_id, seed_molecule_id, mode: str) -> tuple[str, int]:
    """What generated molecules are called in the project: "<seed name> analog 7". Numbers carry on from earlier runs."""
    from sqlalchemy import func

    from app.models.core import ProjectMolecule

    if project_id is None:
        return "Generated", 0
    base = ""
    if seed_molecule_id:
        label = (await db.execute(select(ProjectMolecule.label).where(ProjectMolecule.project_id == project_id, ProjectMolecule.molecule_id == seed_molecule_id))).scalar_one_or_none()
        base = (label or "").strip()[:60]
    if not base:  # the seed has no name of its own: call them after what the project is about, never a bare "Seed"
        base = await project_subject(db, project_id) or ("Scaffold" if mode == "scaffold" else "Generated")
    taken = (await db.execute(select(func.count()).select_from(ProjectMolecule).where(ProjectMolecule.project_id == project_id, ProjectMolecule.label.like(f"{base} analog %")))).scalar_one()
    return base, int(taken)


def _novelty(smiles: str, seeds: list[str] | None) -> float:
    """1 − similarity to the nearest approved drug / seed (0 = identical, 1 = unlike anything known)."""
    near = similarity.nearest(smiles, 1)
    s = near[0].similarity if near else 0.0
    if seeds:
        from rdkit import DataStructs
        from rdkit.Chem import rdFingerprintGenerator

        g = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
        a, b = Chem.MolFromSmiles(smiles), Chem.MolFromSmiles(seeds[0])
        s = max(s, DataStructs.TanimotoSimilarity(g.GetFingerprint(a), g.GetFingerprint(b)))
    return round(1.0 - s, 3)


_ = (cons, Path)
