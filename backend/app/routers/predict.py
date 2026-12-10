from __future__ import annotations

import uuid

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.chem import constraints as cons
from app.clients import pubchem
from app.chem.limits import MAX_SMILES_CHARS
from app.core.deps import Db, User_
from app.core.errors import Invalid
from app.services.constraints import ConstraintService
from app.services.molecules import MoleculeService
from app.services.predictions import PredictionService

router = APIRouter(tags=["predict"])


class PredictIn(BaseModel):
    smiles: str = Field(min_length=1, max_length=5000)
    project_id: uuid.UUID | None = None
    constraint_set_id: uuid.UUID | None = None
    model: str = Field(default="quantum", pattern="^(quantum|classical|both)$")
    name: str | None = Field(default=None, max_length=300)
    model_id: str | None = Field(default=None, max_length=100)  # a catalog model (GET /models); None = the project's default


class RuleIn(BaseModel):
    property_key: str
    kind: str = Field(pattern="^(hard|soft)$")
    operator: str = Field(pattern="^(lt|lte|gt|gte|range)$")
    value_min: float | None = None
    value_max: float | None = None
    weight: float = Field(default=1.0, ge=0)
    direction: str | None = Field(default=None, pattern="^(minimize|maximize)$")


class ConstraintSetIn(BaseModel):
    project_id: uuid.UUID | None = None
    name: str | None = Field(default=None, max_length=120)
    rules: list[RuleIn] = Field(min_length=1, max_length=50)


class EvaluateIn(BaseModel):
    values: dict[str, float | None]


def _rules(items: list[RuleIn]) -> list[cons.Rule]:
    try:
        return [cons.Rule(r.property_key, r.kind, r.operator, r.value_min, r.value_max, r.weight, r.direction) for r in items]
    except cons.ConstraintError as exc:
        raise Invalid(str(exc)) from exc


@router.post("/predict")
async def predict(body: PredictIn, user: User_, db: Db) -> dict:
    """The Molecule Report: prediction (with confidence), the constraint breakdown beside it (never
    baked into it), measured evidence, similar approved drugs, exact RDKit values."""
    return (await PredictionService(db).predict(user.id, body.smiles, body.project_id, body.constraint_set_id, model=body.model, name=body.name, model_id=body.model_id)).as_dict()


@router.get("/molecules/search")
async def search_name(name: str, user: User_) -> dict:
    """Search a drug name (PubChem)."""
    c = await pubchem.lookup_name(name)
    return {"cid": c.cid, "smiles": c.smiles, "formula": c.formula, "iupac_name": c.iupac_name}


@router.get("/molecules/3d")
async def structure_3d(smiles: str, user: User_) -> dict:
    """A 3D structure (ETKDG + force-field relaxed, hydrogens included) of any valid SMILES, as an SDF block for the in-browser viewer."""
    import asyncio

    from app.chem import conformer
    from app.chem.conformer import ConformerError

    smiles = smiles.strip()
    if not smiles or len(smiles) > MAX_SMILES_CHARS:
        raise Invalid(f"give one SMILES of up to {MAX_SMILES_CHARS} characters")
    try:
        mol_block = await asyncio.to_thread(conformer.mol_block, smiles)
    except ConformerError as exc:
        raise Invalid(str(exc)) from exc
    return {"smiles": smiles, "mol_block": mol_block}


@router.post("/molecules/standardise")
async def standardise(body: PredictIn, user: User_, db: Db) -> dict:
    m = await MoleculeService(db).get_or_create(body.smiles)
    return {"molecule_id": str(m.id), "smiles": m.canonical_smiles, "inchikey": m.inchikey, "formula": m.formula}


@router.get("/molecules/{molecule_id}/history")
async def history(molecule_id: uuid.UUID, user: User_, db: Db) -> list[dict]:
    runs = await PredictionService(db).history(user.id, molecule_id)
    return [{"run_id": str(r.id), "created_at": r.created_at.isoformat(), "model_id": str(r.model_id) if r.model_id else None, "in_domain": r.in_domain} for r in runs]


@router.get("/predict/runs/{run_id}/rerun")
async def rerun(run_id: uuid.UUID, user: User_, db: Db) -> dict:
    """Pre-fills a new run's form from an old run's stored config."""
    return await PredictionService(db).rerun_config(user.id, run_id)


@router.post("/constraints", status_code=201)
async def create_constraint_set(body: ConstraintSetIn, user: User_, db: Db) -> dict:
    cs = await ConstraintService(db).create(user.id, body.project_id, body.name, _rules(body.rules))
    return {"id": str(cs.id), "name": cs.name, "rules": len(cs.rules)}


@router.get("/constraints/presets")
async def presets(user: User_, db: Db, project_id: uuid.UUID | None = None) -> list[dict]:
    out = []
    for cs in await ConstraintService(db).list_presets(user.id, project_id):
        out.append({"id": str(cs.id), "name": cs.name, "global": cs.project_id is None,
                    "rules": [{"property_key": r.property_key, "kind": r.kind, "operator": r.operator, "value_min": r.value_min, "value_max": r.value_max, "weight": r.weight, "direction": r.direction} for r in cs.rules]})  # fmt: skip
    return out


@router.post("/constraints/{set_id}/evaluate")
async def evaluate(set_id: uuid.UUID, body: EvaluateIn, user: User_, db: Db) -> dict:
    """Evaluate a set against supplied values (no model call): per-rule actual vs limit."""
    cs = await ConstraintService(db).get(user.id, set_id)
    ev = cons.evaluate(await ConstraintService(db).rules_of(cs.id), body.values)
    return {"passed_hard": ev.passed_hard, "soft_score": ev.soft_score, "explanation": ev.explain(),
            "results": [{"property": r.rule.property_key, "kind": r.rule.kind, "limit": r.rule.limit_text(), "actual": r.actual, "passed": r.passed, "satisfaction": r.satisfaction} for r in ev.results]}  # fmt: skip
