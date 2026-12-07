"""PredictionService: the Molecule Report (docs/design/predict-and-evidence.md).

Prediction, constraints and evidence stay separate: the model's number with its confidence, a
constraint evaluation shown beside it, and — when this exact molecule is in a training dataset —
the *measured* value shown as its own row. RDKit-computed values are exact and labelled as such."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from rdkit import Chem
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chem import descriptors, similarity
from app.config import get_settings
from app.core.cache import cached
from app.core.errors import Conflict
from app.ml import catalog
from app.ml.catalog import production_version
from app.ml.errors import NoProductionModel
from app.ml.tasks import TASK_BY_KEY
from app.models.core import Project, ProjectMember
from app.models.ml import Dataset, DatasetLabel, MLModel, PredictionRun, PredictionValue, Property
from app.services.constraints import ConstraintService
from app.services.molecules import MoleculeService
from app.services.report_view import prediction_entry
from app.services.verdict import sections, verdict

DISCLAIMER = "Predictions are screening aids, not clinical evidence."


@dataclass(slots=True)
class Report:
    molecule_id: uuid.UUID
    smiles: str
    inchikey: str
    run_id: uuid.UUID
    model_version: str | None
    computed: dict
    predictions: dict[str, dict]
    evidence: dict[str, list[dict]]
    constraints: dict | None
    similar_drugs: list[dict]
    warnings: list[str] = field(default_factory=list)
    disclaimer: str = DISCLAIMER
    input_smiles: str | None = None  # exactly what was entered (or looked up by name), before cleaning
    rejection: dict | None = None  # set when the models cannot score this structure: why, and what to try
    verdict: dict | None = None  # headline, concerns, trust and next steps (app.services.verdict)
    sections: list[dict] = field(default_factory=list)  # prediction keys grouped for display
    model_id: str = "standard"
    model_name: str = "Standard"

    def as_dict(self) -> dict:
        from dataclasses import asdict

        return asdict(self)


REJECTIONS = {
    "too_small": ("Too small to score", "has only {heavy} heavy atom(s) after cleaning, and the models are trained on drug-like molecules of at least 3"),
    "too_large": ("Too large to score", "has more than 100 heavy atoms; the models are trained on small molecules"),
    "mol_weight_over_limit": ("Too heavy to score", "is heavier than 1,000 Da; the models are trained on small molecules"),
    "non_organic_element": ("Contains elements the models do not know", "contains elements outside the organic set (C, H, N, O, F, P, S, Cl, Br, I)"),
    "standardisation_failed": ("Could not be cleaned", "could not be standardised, so there is no reliable structure to score"),
    "unparseable": ("Not a valid structure", "could not be read as a chemical structure"),
}  # fmt: skip


def explain_rejection(code: str, typed: str | None, cleaned: str, heavy: int) -> dict:
    """Plain language for a structure the models refuse: what we understood and what to try instead."""
    title, why = REJECTIONS.get(code, ("Cannot be scored", "cannot be scored by the models"))
    parts = [f"The structure {why.format(heavy=heavy)}."]
    if typed and typed.strip() != cleaned:
        parts.insert(0, f"You entered {typed.strip()}. The platform keeps the largest organic fragment of a salt or mixture, which left {cleaned}.")
    hint = ("Its exact properties are still calculated below and you can view and save it. For model predictions, try the active fragment or a smaller analogue."
            if code in ("too_large", "mol_weight_over_limit") else
            "Enter the organic active molecule: a drug name (e.g. caffeine), or a SMILES for the compound itself rather than its salt or an inorganic form.")
    return {"code": code, "title": title, "message": " ".join(parts), "heavy_atoms": heavy, "hint": hint}  # fmt: skip


MODEL_NAMES = {"quantum": "hqnn", "classical": "hqnn-classical"}  # registry names of the default model's two ensembles


class _NoRuntimeEngine:
    def predict(self, smiles: list[str]):
        raise NoProductionModel("the ML runtime is not installed in this image")


@lru_cache
def get_engine(registry_name: str = "hqnn"):
    """A production inference engine, loaded lazily (it raises NoProductionModel until a model has
    been promoted). The quantum model and its classical twin are separate registry entries."""
    spec = next((s for s in catalog.models() if registry_name in (s.quantum, s.classical)), catalog.STANDARD)
    try:
        return catalog.ENGINES[spec.engine](catalog.registry_root(), registry_name)
    except ImportError:  # lean API image without the `ml` extra: RDKit-computed values only
        return _NoRuntimeEngine()


@lru_cache(maxsize=16)
def pinned_engine(root: str, registry_name: str, version: str):
    """An engine fixed to one trained version, for testing a run before (or without) promoting it."""
    from app.ml.inference import InferenceEngine

    return InferenceEngine(Path(root), registry_name, pin=version)


def _encode_prediction(p) -> dict | None:
    if p is None:
        return None
    from dataclasses import asdict

    return asdict(p)


def _decode_prediction(d: dict | None):
    if d is None:
        return None
    from app.ml.inference import MoleculePrediction, TaskPrediction

    return MoleculePrediction(**{**d, "tasks": {k: TaskPrediction(**v) for k, v in d["tasks"].items()}})


class PredictionService:
    def __init__(self, db: AsyncSession, engine=None, spec: catalog.ModelSpec | None = None):
        self.db = db
        self._engine = engine
        self.spec = spec or catalog.STANDARD  # which catalog model scores the molecules

    def _engine_for(self, which: str):
        if self._engine is not None:  # tests inject one engine for the quantum slot
            return self._engine if which == "quantum" else None
        registry_name = self.spec.registry(which)
        return get_engine(registry_name) if registry_name else None

    def _predict(self, smiles: str, which: str = "quantum"):
        eng = self._engine_for(which)
        if eng is None:
            return None
        try:
            return eng.predict([smiles])[0]
        except NoProductionModel:
            return None  # RDKit-computed values are still returned

    async def _predict_cached(self, smiles: str, which: str = "quantum"):
        """The same molecule under the same production model version always gives the same numbers,
        so they come from the shared cache after the first time. The key holds the version, so
        promoting a new model needs no invalidation: its first prediction is simply a miss."""
        registry_name = self.spec.registry(which)
        version = None if self._engine is not None or registry_name is None else production_version(registry_name)
        if version is None:  # no promoted model (or an injected test engine): nothing to key on
            return self._predict(smiles, which)

        async def produce():
            return self._predict(smiles, which)

        return await cached("prediction2", (registry_name, version, smiles), get_settings().cache_ttl_prediction_s, produce,
                            encode=_encode_prediction, decode=_decode_prediction)  # fmt: skip

    async def predict(self, user_id: uuid.UUID, smiles: str, project_id: uuid.UUID | None = None, constraint_set_id: uuid.UUID | None = None,
                      job_id: uuid.UUID | None = None, model: str = "quantum", name: str | None = None, model_id: str | None = None) -> Report:  # fmt: skip
        if model not in ("quantum", "classical", "both"):
            from app.core.errors import Invalid

            raise Invalid("model must be quantum, classical or both")
        if project_id is not None:  # molecules and runs are only ever written into a project the caller can edit
            from app.core.deps import require_project

            await require_project(self.db, user_id, project_id, "editor")
            if model_id is None:  # the project's own default, unless the caller picked one
                model_id = (await self.db.execute(select(Project.default_model).where(Project.id == project_id))).scalar_one_or_none()
        self.spec = catalog.require_model(model_id) if model_id else self.spec
        if constraint_set_id is not None:  # another user's rules are never readable through a prediction
            await ConstraintService(self.db).get(user_id, constraint_set_id)
        mol_row = await MoleculeService(self.db).get_or_create(smiles)
        mol = Chem.MolFromSmiles(mol_row.canonical_smiles)
        computed = descriptors.compute(mol)
        # "both" shows the circuit and its matched classical twin side by side, the point of the study
        primary = "classical" if model == "classical" else "quantum"
        pred = await self._predict_cached(mol_row.canonical_smiles, primary)
        twin = await self._predict_cached(mol_row.canonical_smiles, "classical") if model == "both" else None
        rejected = next((w.split(": ", 1)[1] for w in (pred.warnings if pred else []) if w.startswith("rejected: ")), None)
        if rejected:  # the models are fine; this structure is the problem, and the page explains why
            warnings = [w for w in pred.warnings if not w.startswith("rejected: ")]
        else:
            warnings = list(pred.warnings) if pred else [f"no production {primary} model is available: showing RDKit-computed values only"]
            if model == "both" and twin is None:
                warnings.append("no production classical model is available for the side-by-side comparison")

        model_row = await self._production_model(primary)
        run = PredictionRun(molecule_id=mol_row.id, model_id=model_row.id if model_row else None, requested_by=user_id, project_id=project_id,
                            job_id=job_id, constraint_set_id=constraint_set_id, in_domain=pred.in_domain if pred else None,
                            config={"model": model, "model_id": self.spec.id, "smiles": mol_row.canonical_smiles, "size": pred.size if pred else None, "warnings": list(pred.warnings) if pred else [], "constraint_set_id": str(constraint_set_id) if constraint_set_id else None})  # fmt: skip
        self.db.add(run)
        await self.db.flush()

        await self._ensure_properties({**{k: None for k in computed["values"]}, **({k: None for k in pred.tasks} if pred else {})})
        predictions: dict[str, dict] = {}
        for key, val in computed["values"].items():
            self.db.add(PredictionValue(run_id=run.id, property_key=key, value=val, confidence=1.0, source="rdkit"))
        if pred:
            for key, tp in pred.tasks.items():
                self.db.add(PredictionValue(run_id=run.id, property_key=key, value=tp.value, confidence=tp.confidence, source="model"))
                predictions[key] = prediction_entry(key, tp.value, tp.confidence, tp.confidence_label, tp.kind)
                if twin is not None and key in twin.tasks:
                    predictions[key]["classical"] = {"value": twin.tasks[key].value, "confidence": twin.tasks[key].confidence,
                                                     "confidence_label": twin.tasks[key].confidence_label}  # fmt: skip
        values_for_constraints: dict[str, float | None] = {**computed["values"], **{k: v["value"] for k, v in predictions.items()}}

        constraints_out = None
        if constraint_set_id:
            _, ev = await ConstraintService(self.db).evaluate_and_store(constraint_set_id, mol_row.id, run.id, values_for_constraints)
            constraints_out = {
                "passed_hard": ev.passed_hard, "soft_score": ev.soft_score, "explanation": ev.explain(),
                "results": [{"property": r.rule.property_key, "kind": r.rule.kind, "limit": r.rule.limit_text(), "actual": r.actual,
                             "passed": r.passed, "satisfaction": r.satisfaction} for r in ev.results],
            }  # fmt: skip
        if project_id:
            pm = MoleculeService(self.db)
            await pm.add_to_project(project_id, mol_row.id, user_id, label=name)
            await pm.advance_if_earlier(project_id, mol_row.id, "screened")

        report = Report(
            molecule_id=mol_row.id, smiles=mol_row.canonical_smiles, inchikey=mol_row.inchikey, run_id=run.id,
            model_version=model_row.version if model_row else None, computed=computed, predictions=predictions,
            evidence={"experimental": await self.experimental(mol_row.id)}, constraints=constraints_out,
            similar_drugs=[{"name": n.name, "smiles": n.smiles, "similarity": round(n.similarity, 3)} for n in similarity.nearest(mol_row.canonical_smiles, 5)],
            warnings=warnings, input_smiles=smiles.strip(), model_id=self.spec.id, model_name=self.spec.name,
        )  # fmt: skip
        if rejected:
            report.rejection = explain_rejection(rejected, smiles, mol_row.canonical_smiles, mol.GetNumHeavyAtoms())
            report.similar_drugs = []  # "nearest drugs" to an ion or a fragment are all 0% and mean nothing
        if pred and pred.qed_check:
            report.computed["qed_check"] = pred.qed_check
        if not rejected:
            report.sections = sections(predictions)
            report.verdict = verdict(predictions, pred.in_domain if pred else None, pred.size if pred else None, constraints_out)
        return report

    async def experimental(self, molecule_id: uuid.UUID) -> list[dict]:
        """Measured values from training datasets for this exact molecule (shown next to, never merged
        into, the prediction)."""
        rows = (await self.db.execute(
            select(DatasetLabel, Dataset.name).join(Dataset, Dataset.id == DatasetLabel.dataset_id).where(DatasetLabel.molecule_id == molecule_id))).all()  # fmt: skip
        return [{"property": lb.property_key, "value": lb.value, "dataset": ds, "kind": "measured"} for lb, ds in rows]

    async def _production_model(self, which: str = "quantum") -> MLModel | None:
        """The row of the model that produced this run's numbers (quantum and classical are separate rows)."""
        q = select(MLModel).where(MLModel.status == "production", MLModel.name == self.spec.registry(which)).order_by(MLModel.created_at.desc()).limit(1)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def _ensure_properties(self, keys: dict[str, None]) -> None:
        have = set((await self.db.execute(select(Property.key).where(Property.key.in_(list(keys))))).scalars())
        for k in keys:
            if k in have:
                continue
            if k in TASK_BY_KEY:
                t = TASK_BY_KEY[k]
                self.db.add(Property(key=k, display_name=t.name, unit=t.unit, category=t.head.value, kind=t.kind.value))
            else:
                disp, unit, cat = descriptors.COMPUTED_PROPERTIES.get(k, (k, "", "computed"))
                self.db.add(Property(key=k, display_name=disp, unit=unit, category=cat, kind="regression"))
        await self.db.flush()

    async def history(self, user_id: uuid.UUID, molecule_id: uuid.UUID, limit: int = 50) -> list[PredictionRun]:
        """Insert-only runs: a history view is a SELECT. Re-run pre-fills from `config`."""
        mine = select(ProjectMember.project_id).where(ProjectMember.user_id == user_id, ProjectMember.accepted_at.is_not(None))
        q = select(PredictionRun).where(PredictionRun.molecule_id == molecule_id,
                                        or_(and_(PredictionRun.project_id.is_(None), PredictionRun.requested_by == user_id), PredictionRun.project_id.in_(mine)))
        return list((await self.db.execute(q.order_by(PredictionRun.created_at.desc()).limit(limit))).scalars())

    async def rerun_config(self, user_id: uuid.UUID, run_id: uuid.UUID) -> dict:
        run = (await self.db.execute(select(PredictionRun).where(PredictionRun.id == run_id, PredictionRun.requested_by == user_id))).scalar_one_or_none()
        if run is None:
            raise Conflict("run not found")
        return dict(run.config or {})

