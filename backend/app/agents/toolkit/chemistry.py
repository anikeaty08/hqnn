"""Exact chemistry: values RDKit computes deterministically, rule checks with reasons, structure
clean-up and searches. Nothing here is a model guess, so the numbers are exact for the input given."""

from __future__ import annotations

import asyncio
import uuid

from rdkit import Chem, DataStructs
from rdkit.Chem import rdFingerprintGenerator
from sqlalchemy import select

from app.agents.context import AppContext
from app.chem import constraints as cons
from app.chem import descriptors, similarity
from app.chem.standardize import standardise_with_stats
from app.core.db import session_scope
from app.core.deps import require_project
from app.core.errors import Invalid
from app.models.core import Molecule, ProjectMolecule

MAX_MOLECULES = 25
_morgan = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)


def _mol(smiles: str) -> Chem.Mol:
    m = Chem.MolFromSmiles(smiles or "")
    if m is None:
        raise Invalid(f"{smiles!r} is not a valid SMILES")
    return m


async def compute_descriptors(ctx: AppContext, smiles: list[str]) -> dict:
    """Every RDKit value for each molecule: physicochemistry, drug-likeness rules, structural alerts."""
    if not smiles or len(smiles) > MAX_MOLECULES:
        raise Invalid(f"give between 1 and {MAX_MOLECULES} molecules")
    out = []
    for s in smiles:
        d = descriptors.compute(_mol(s))
        out.append({"smiles": Chem.MolToSmiles(_mol(s)), "values": {k: round(v, 4) for k, v in d["values"].items()},
                    "rules": d.get("rules"), "alerts": d.get("alerts"), "boiled_egg": d.get("boiled_egg")})  # fmt: skip
    return {"source": "RDKit (computed exactly, not predicted)", "molecules": out}


async def check_constraints(ctx: AppContext, smiles: str, constraint_set_id: str | None = None, preset: str | None = None) -> dict:
    """Check one molecule against a saved constraint set or a named preset; each rule's verdict with its reason.
    Only RDKit-computed properties are checked here; predicted endpoints need predict_properties first."""
    if bool(constraint_set_id) == bool(preset):
        raise Invalid(f"give exactly one of constraint_set_id or preset (presets: {sorted(cons.PRESETS)})")
    if preset:
        if preset not in cons.PRESETS:
            raise Invalid(f"unknown preset {preset!r}; presets: {sorted(cons.PRESETS)}")
        rules, name = cons.PRESETS[preset], preset
    else:
        from app.services.constraints import ConstraintService

        try:
            set_id = uuid.UUID(constraint_set_id)
        except ValueError as exc:
            raise Invalid("constraint_set_id is not a valid id") from exc
        async with session_scope() as db:
            svc = ConstraintService(db)
            cs = await svc.get(ctx.user_id, set_id)
            rules, name = await svc.rules_of(set_id), cs.name or "ad hoc set"
    values = descriptors.compute(_mol(smiles))["values"]
    ev = cons.evaluate(rules, values)
    return {
        "constraint_set": name, "passed_hard": ev.passed_hard, "soft_score": None if ev.soft_score is None else round(ev.soft_score, 3),
        "rules": [{"property": r.rule.property_key, "kind": r.rule.kind, "limit": r.rule.limit_text(), "actual": None if r.actual is None else round(r.actual, 3),
                   "passed": r.passed, "reason": r.reason} for r in ev.results],
        "explanation": ev.explain(),
    }  # fmt: skip


async def standardize_molecule(ctx: AppContext, smiles: str) -> dict:
    """Clean a structure the way the platform stores it: largest organic fragment, neutralised,
    canonical tautomer. Says what was wrong if it cannot be parsed."""
    st = standardise_with_stats(smiles)
    if st.error:
        return {"input": smiles, "ok": False, "error": st.error, "message": st.message}
    mol = Chem.MolFromSmiles(st.smiles)
    from rdkit.Chem.rdMolDescriptors import CalcMolFormula

    return {"input": smiles, "ok": True, "smiles": st.smiles, "inchikey": st.inchikey, "formula": CalcMolFormula(mol),
            "changed": Chem.MolToSmiles(_mol(smiles)) != st.smiles, "fragments_in_input": st.stats.get("fragments"),
            "heavy_atoms": st.stats.get("heavy")}  # fmt: skip


async def _project_molecules(ctx: AppContext, project_id: str | None) -> list[tuple[str, str | None, str]]:
    pid = uuid.UUID(project_id) if project_id else ctx.project_id
    if pid is None:
        raise Invalid("this chat is not in a project; use scope=approved_drugs, or give a project_id")
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "viewer")
        rows = (await db.execute(
            select(Molecule.canonical_smiles, ProjectMolecule.label, ProjectMolecule.stage)
            .join(ProjectMolecule, ProjectMolecule.molecule_id == Molecule.id)
            .where(ProjectMolecule.project_id == pid, ProjectMolecule.deleted_at.is_(None)).limit(20_000)
        )).all()  # fmt: skip
    return [(s, n, st) for s, n, st in rows]


async def substructure_search(ctx: AppContext, smarts: str, scope: str = "project", project_id: str | None = None, limit: int = 25) -> dict:
    """Molecules containing a substructure (SMARTS or SMILES), in the project or among approved drugs."""
    patt = Chem.MolFromSmarts(smarts) or Chem.MolFromSmiles(smarts)
    if patt is None:
        raise Invalid(f"{smarts!r} is not a valid SMARTS or SMILES pattern")
    pool = await _pool(ctx, scope, project_id)
    def scan() -> list[dict]:
        out = []
        for smi, name, stage in pool:
            m = Chem.MolFromSmiles(smi)
            if m is not None and m.HasSubstructMatch(patt):
                out.append({"smiles": smi, "name": name, **({"stage": stage} if stage else {})})
        return out

    hits = await asyncio.to_thread(scan)  # thousands of molecules must not block the event loop
    return {"pattern": smarts, "scope": scope, "searched": len(pool), "matches": len(hits), "results": hits[: max(1, min(limit, 100))]}


async def similarity_search(ctx: AppContext, smiles: str, scope: str = "project", project_id: str | None = None, k: int = 10, min_similarity: float = 0.3) -> dict:
    """Nearest molecules by Tanimoto similarity (Morgan radius 2, 2048 bits), in the project or among approved drugs."""
    fp = _morgan.GetFingerprint(_mol(smiles))
    pool = await _pool(ctx, scope, project_id)
    def scan() -> list[dict]:
        out = []
        for smi, name, stage in pool:
            m = Chem.MolFromSmiles(smi)
            if m is None:
                continue
            sim = DataStructs.TanimotoSimilarity(fp, _morgan.GetFingerprint(m))
            if sim >= min_similarity:
                out.append({"smiles": smi, "name": name, "similarity": round(sim, 3), **({"stage": stage} if stage else {})})
        return out

    scored = await asyncio.to_thread(scan)
    scored.sort(key=lambda r: -r["similarity"])
    return {"query": smiles, "scope": scope, "searched": len(pool), "results": scored[: max(1, min(k, 50))]}


async def _pool(ctx: AppContext, scope: str, project_id: str | None) -> list[tuple[str, str | None, str | None]]:
    if scope == "approved_drugs":
        return [(s, n, None) for n, s, _ in similarity._library()]
    if scope == "project":
        return await _project_molecules(ctx, project_id)
    raise Invalid("scope must be 'project' or 'approved_drugs'")
