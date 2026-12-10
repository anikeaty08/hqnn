"""Adapts a v2 `Predictor` to the shapes the platform's `InferenceEngine` returns."""

from __future__ import annotations

from pathlib import Path

from app.ml.qdrug.catalogue import catalogue
from app.ml.qdrug.predictor import MIN_TRAIN_LABELS, Predictor

# non-core endpoints are reported only when the held-out score shows the model learned something
MIN_SCORE = {"classification": 0.65, "regression": 0.3}


class V2Model:
    def __init__(self, version: str, model_dir: Path):
        self.version = version
        self.predictor = Predictor(model_dir)
        known = catalogue()
        self.reported = [
            e.key
            for e in self.predictor.endpoints.itertuples()
            if e.key in known and e.train_labels >= MIN_TRAIN_LABELS and (known[e.key].core or e.test_score >= MIN_SCORE[e.kind])
        ]
        table = self.predictor.endpoints
        labelled = table["key"].isin(self.reported)
        # typical size of an endpoint's values, to judge how much member disagreement matters
        self.scale = {k: float(sd) for k, sd in zip(table.loc[labelled, "key"], self._target_sd()[labelled.to_numpy()])}

    def _target_sd(self):
        return self.predictor.members[0][2]

    def confidence(self, key: str, kind: str, spread: float, in_domain: bool) -> tuple[float, str]:
        """From the disagreement between ensemble members; out-of-domain molecules are always low."""
        full = 0.25 if kind == "classification" else 0.5 * self.scale[key]
        score = max(0.0, min(1.0, 1.0 - spread / full)) if full > 0 else 0.0
        if not in_domain:
            return score * 0.5, "low"
        return score, "high" if score >= 0.75 else "medium" if score >= 0.45 else "low"

    def predict(self, smiles: list[str]) -> list[dict]:
        return self.predictor.predict(smiles, self.reported)

    def attribute_atoms(self, smiles: str, key: str) -> dict:
        if key not in self.reported:
            raise KeyError(f"{key!r} is not an endpoint this model reports")
        res = self.predictor.attribute_atoms(smiles, key)
        peak = max((abs(s) for s in res["atom_scores"]), default=0.0) or 1.0
        return {"smiles": res["smiles"], "task": key, "base_value": res["value"], "atom_scores": res["atom_scores"],
                "normalised": [s / peak for s in res["atom_scores"]], "method": res["method"], "model_version": self.version}  # fmt: skip
