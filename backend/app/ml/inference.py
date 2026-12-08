"""Inference engine used by the platform's PredictionService (phase 2) and by Ask AI tools.

Loads the production ensemble from the registry; `reload_if_changed()` swaps in a newly promoted
version without a restart (hqnn.md: "the inference engine loads the new version without a
restart"). The swap is one atomic reference assignment, so in-flight predictions finish on the
old version."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from rdkit import Chem
from rdkit.Chem import QED

from app.ml import curation, features
from app.ml.ensemble import predict_ensemble
from app.ml.errors import NoProductionModel  # noqa: F401  (re-exported for callers)
from app.ml.fit import load_artifact
from app.ml.registry import ModelCard, Registry
from app.ml.serving.size_domain import check_size, label_for_confidence
from app.ml.tasks import TASKS, Kind

MIN_TRAIN_LABELS = 50  # do not report a task the model barely saw


@dataclass(slots=True)
class TaskPrediction:
    key: str
    value: float
    confidence: float
    confidence_label: str
    kind: str
    test_score: float | None = None  # held-out score of this endpoint, when the model records one


@dataclass(slots=True)
class MoleculePrediction:
    smiles: str
    inchikey: str
    in_domain: bool
    max_similarity: float
    model_version: str
    tasks: dict[str, TaskPrediction] = field(default_factory=dict)
    qed_check: dict[str, float] | None = None
    warnings: list[str] = field(default_factory=list)
    size: str = "typical"  # typical | large | beyond (app.ml.serving.size_domain)


@dataclass(slots=True)
class _Loaded:
    version: str
    members: list
    t_scalers: list
    scaler: features.FeatureScaler
    train_fp: np.ndarray
    card: ModelCard
    reported: list[int]  # task indices with enough training labels



class InferenceEngine:
    def __init__(self, registry_root: Path, name: str = "hqnn", pin: str | None = None):
        self.registry = Registry(registry_root)
        self.name = name
        self.pin = pin  # serve exactly this version (testing a trained run) instead of the production one
        self._lock = threading.Lock()
        self._loaded: _Loaded | None = None

    def _load(self, version: str):
        model_dir = self.registry.root / self.name / version
        if (model_dir / "model.pt").exists():  # a QDrugNet v2 model
            from app.ml.qdrug.engine import V2Model

            return V2Model(version, model_dir)
        members, t_scalers, scaler, train_fp, card = load_artifact(self.registry, self.name, version)
        reported = [j for j, t in enumerate(TASKS) if card.task_label_counts.get(t.key, 0) >= MIN_TRAIN_LABELS]
        return _Loaded(version, members, t_scalers, scaler, train_fp, card, reported)

    def reload_if_changed(self) -> bool:
        """True if a different production version was loaded."""
        current = self.pin or self.registry.production_version(self.name)
        if current is None:
            raise NoProductionModel(f"no production version of {self.name!r}")
        if self._loaded and self._loaded.version == current:
            return False
        fresh = self._load(current)  # load fully before swapping
        with self._lock:
            self._loaded = fresh
        return True

    @property
    def version(self) -> str | None:
        return self._loaded.version if self._loaded else None

    def predict(self, smiles: list[str]) -> list[MoleculePrediction]:
        self.reload_if_changed()
        loaded = self._loaded
        assert loaded is not None
        if not isinstance(loaded, _Loaded):
            return self._predict_v2(loaded, smiles)
        cfg = curation.CurationConfig(canonical_tautomer=True)
        results: list[MoleculePrediction | None] = [None] * len(smiles)
        std = [curation.standardise(s, cfg) for s in smiles]
        ok_idx = [i for i, m in enumerate(std) if m.reason is None]
        for i, m in enumerate(std):
            if m.reason is not None:
                results[i] = MoleculePrediction(smiles[i], "", False, 0.0, loaded.version, warnings=[f"rejected: {m.reason}"])
        if ok_idx:
            desc, fp, fok = features.featurise([std[i].smiles for i in ok_idx])
            x = features.combine(loaded.scaler.transform(desc), fp)
            ep = predict_ensemble(loaded.members, loaded.t_scalers, x, fp, loaded.train_fp)
            weight_column = features.descriptor_names().index("MolWt")
            for k, i in enumerate(ok_idx):
                mp = MoleculePrediction(
                    smiles[i], std[i].inchikey, bool(ep.in_domain[k]), float(ep.max_similarity[k]), loaded.version
                )
                if not mp.in_domain:
                    mp.warnings.append("far from the training data: treat predictions with caution")
                size = check_size(float(desc[k, weight_column]), float(loaded.scaler.median[weight_column]), float(loaded.scaler.hi[weight_column]))
                mp.size = size.level
                if size.message:
                    mp.warnings.append(size.message)
                    mp.in_domain = mp.in_domain and size.level != "beyond"
                for j in loaded.reported:
                    t = TASKS[j]
                    confidence = min(float(ep.confidence[k, j]), size.confidence_cap)
                    word = ep.confidence_label(k, j) if size.level == "typical" else label_for_confidence(confidence)
                    mp.tasks[t.key] = TaskPrediction(t.key, float(ep.mean[k, j]), confidence, word if mp.in_domain else "low", t.kind.value)
                if "qed" in mp.tasks:
                    mol = Chem.MolFromSmiles(std[i].smiles)
                    exact = float(QED.qed(mol))
                    mp.qed_check = {"predicted": mp.tasks["qed"].value, "exact": exact,
                                    "abs_error": abs(mp.tasks["qed"].value - exact)}  # fmt: skip
                results[i] = mp
        return [r for r in results if r is not None]



    @staticmethod
    def _predict_v2(model, smiles: list[str]) -> list[MoleculePrediction]:
        results = []
        for raw, out in zip(smiles, model.predict(smiles)):
            if out.get("error"):
                results.append(MoleculePrediction(raw, "", False, 0.0, model.version, warnings=[f"rejected: {out['error']}"]))
                continue
            mp = MoleculePrediction(raw, out["inchikey"], out["in_domain"], out["max_similarity"], model.version)
            if not mp.in_domain:
                mp.warnings.append("far from the training data: treat predictions with caution")
            for key, e in out["endpoints"].items():
                confidence, label = model.confidence(key, e["kind"], e["spread"], mp.in_domain)
                mp.tasks[key] = TaskPrediction(key, e["value"], confidence, label, e["kind"], e["test_score"])
            if "qed" in mp.tasks:
                exact, guess = out["qed_exact"], mp.tasks["qed"].value
                mp.qed_check = {"predicted": guess, "exact": exact, "abs_error": abs(guess - exact)}
            results.append(mp)
        return results

    def attribute_atoms(self, smiles: str, task_key: str, radius: int = 2) -> dict:
        """Fingerprint-occlusion attribution: zero the Morgan bits whose environment touches an atom
        and see how the ensemble's prediction for `task_key` moves. A *model* attribution (what the
        model uses), not a causal statement about the molecule. Positive = pushes the value up."""
        from rdkit.Chem import rdFingerprintGenerator

        self.reload_if_changed()
        loaded = self._loaded
        assert loaded is not None
        if not isinstance(loaded, _Loaded):
            return loaded.attribute_atoms(smiles, task_key)
        j = next((i for i, t in enumerate(TASKS) if t.key == task_key), None)
        if j is None or j not in loaded.reported:
            raise KeyError(f"{task_key!r} is not a task this model reports")
        std = curation.standardise(smiles, curation.CurationConfig(canonical_tautomer=True))
        if std.reason:
            raise ValueError(f"cannot explain: {std.reason}")
        mol = Chem.MolFromSmiles(std.smiles)
        desc, fp, _ = features.featurise([std.smiles])
        gen = rdFingerprintGenerator.GetMorganGenerator(radius=radius, fpSize=features.MORGAN_BITS)
        ao = rdFingerprintGenerator.AdditionalOutput()
        ao.AllocateBitInfoMap()
        gen.GetFingerprint(mol, additionalOutput=ao)
        bit_info = ao.GetBitInfoMap()  # bit → [(center atom, radius), ...]
        env_atoms: dict[int, set[int]] = {}
        for bit, envs in bit_info.items():
            atoms: set[int] = set()
            for center, r in envs:
                if r == 0:
                    atoms.add(center)
                else:
                    bonds = Chem.FindAtomEnvironmentOfRadiusN(mol, r, center)
                    atoms |= {center} | {a for b in bonds for a in (mol.GetBondWithIdx(b).GetBeginAtomIdx(), mol.GetBondWithIdx(b).GetEndAtomIdx())}
            env_atoms[bit] = atoms

        def value(fp_row: np.ndarray) -> float:
            x = features.combine(loaded.scaler.transform(desc), fp_row[None, :])
            ep = predict_ensemble(loaded.members, loaded.t_scalers, x, fp_row[None, :], loaded.train_fp)
            return float(ep.mean[0, j])

        base = value(fp[0])
        scores = []
        for atom in range(mol.GetNumAtoms()):
            masked = fp[0].copy()
            for bit, atoms in env_atoms.items():
                if atom in atoms:
                    masked[bit] = 0
            scores.append(base - value(masked))
        peak = max((abs(s) for s in scores), default=0.0) or 1.0
        return {"smiles": std.smiles, "task": task_key, "base_value": base, "atom_scores": scores, "normalised": [s / peak for s in scores],
                "method": "morgan-occlusion", "model_version": loaded.version}  # fmt: skip


_ = Kind  # re-exported for type consumers
