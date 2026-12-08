"""Load a saved ensemble and predict from SMILES.

    python -m app.ml.qdrug.predictor --model MODEL_DIR "CC(=O)Oc1ccccc1C(=O)O"

A model directory holds: model.pt (config, weights, scalers), endpoints.csv (name, kind, label
count and held-out score per endpoint) and train_fp.npz (applicability domain)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from app.ml import features
from app.ml.qdrug import inputs
from app.ml.qdrug.net import NetConfig, QDrugNet

MIN_TRAIN_LABELS = 50
AD_THRESHOLD = 0.3  # max Tanimoto to the training set below which a molecule is far from the data


class Predictor:
    def __init__(self, model_dir: str | Path, device: str | None = None):
        d = Path(model_dir)
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        blob = torch.load(d / "model.pt", map_location="cpu", weights_only=True)
        self.meta = blob["meta"]
        self.scaler = features.FeatureScaler.from_dict(blob["scaler"])
        cfg = NetConfig(**blob["net_config"])
        self.members = []
        for m in blob["members"]:
            net = QDrugNet(cfg)
            net.load_state_dict(m["state"])
            self.members.append((net.to(self.device).eval(), m["mu"].numpy(), m["sd"].numpy()))
        self.endpoints = pd.read_csv(d / "endpoints.csv")
        self.is_cls = (self.endpoints["kind"] == "classification").to_numpy()
        packed = np.load(d / "train_fp.npz")["packed"]
        self._train_fp = packed

    # ---- core --------------------------------------------------------------------------------------
    def predict_matrix(self, desc: np.ndarray, morgan: np.ndarray, extra: np.ndarray | None):
        """(mean, member std), each [n, n_endpoints]."""
        if (extra is None) == (self.meta["feature_set"] == "rich"):
            raise ValueError(f"model expects the {self.meta['feature_set']!r} feature set")
        x = torch.tensor(inputs.assemble(self.scaler.transform(desc), morgan, extra), device=self.device)
        preds = []
        with torch.no_grad():
            for net, mu, sd in self.members:
                z = torch.cat([net(x[i : i + 2048]) for i in range(0, len(x), 2048)]).float().cpu().numpy()
                preds.append(np.where(self.is_cls, 1 / (1 + np.exp(-np.clip(z, -50, 50))), z * sd + mu))
        stack = np.stack(preds)
        return stack.mean(0), stack.std(0)

    def similarity(self, morgan: np.ndarray, block: int = 20000) -> np.ndarray:
        """Max Tanimoto of each query to the training fingerprints."""
        best = np.zeros(len(morgan), np.float32)
        for i in range(0, len(self._train_fp), block):
            train = np.unpackbits(self._train_fp[i : i + block], axis=1)
            best = np.maximum(best, features.max_tanimoto(morgan, train))
        return best

    def featurise(self, smiles: list[str]):
        desc, fp, ok = features.featurise(smiles)
        names = features.descriptor_names()
        want = self.meta["descriptor_names"]
        if names != want:  # a different RDKit version: reorder by name, missing ones become NaN
            at = {n: i for i, n in enumerate(names)}
            desc = np.stack([desc[:, at[n]] if n in at else np.full(len(desc), np.nan, np.float32) for n in want], axis=1)
        extra = inputs.extra_features(smiles) if self.meta["feature_set"] == "rich" else None
        return desc, fp, extra, ok

    # ---- public ------------------------------------------------------------------------------------
    def predict(self, smiles: list[str], endpoints: list[str] | None = None) -> list[dict]:
        from rdkit import Chem
        from rdkit.Chem import QED

        from app.ml import curation

        cfg = curation.CurationConfig(canonical_tautomer=True)
        std = [curation.standardise(s, cfg) for s in smiles]
        results: list[dict] = [{"smiles": s, "error": m.reason} for s, m in zip(smiles, std)]
        ok = [i for i, m in enumerate(std) if m.reason is None]
        if not ok:
            return results
        clean = [std[i].smiles for i in ok]
        desc, fp, extra, _ = self.featurise(clean)
        mean, spread = self.predict_matrix(desc, fp, extra)
        sim = self.similarity(fp)
        table = self.endpoints
        wanted = set(endpoints) if endpoints else None
        for row, i in enumerate(ok):
            out = {}
            for j, e in enumerate(table.itertuples()):
                if e.train_labels < MIN_TRAIN_LABELS or (wanted is not None and e.key not in wanted):
                    continue
                out[e.key] = {
                    "value": float(mean[row, j]),
                    "spread": float(spread[row, j]),
                    "kind": e.kind,
                    "test_score": None if pd.isna(e.test_score) else float(e.test_score),
                }
            results[i] = {
                "smiles": smiles[i],
                "standardised": clean[row],
                "inchikey": std[i].inchikey,
                "max_similarity": float(sim[row]),
                "in_domain": bool(sim[row] >= AD_THRESHOLD),
                "qed_exact": float(QED.qed(Chem.MolFromSmiles(clean[row]))),
                "endpoints": out,
            }
        return results

    def attribute_atoms(self, smiles: str, endpoint: str, radius: int = 2) -> dict:
        """Occlude the Morgan bits that touch each atom and see how the prediction moves. This says
        what the model uses, not what causes the property."""
        from rdkit import Chem
        from rdkit.Chem import rdFingerprintGenerator

        from app.ml import curation

        j = int(np.flatnonzero(self.endpoints["key"].to_numpy() == endpoint)[0])
        std = curation.standardise(smiles, curation.CurationConfig(canonical_tautomer=True))
        if std.reason:
            raise ValueError(f"cannot explain: {std.reason}")
        mol = Chem.MolFromSmiles(std.smiles)
        desc, fp, extra, _ = self.featurise([std.smiles])
        gen = rdFingerprintGenerator.GetMorganGenerator(radius=radius, fpSize=features.MORGAN_BITS)
        ao = rdFingerprintGenerator.AdditionalOutput()
        ao.AllocateBitInfoMap()
        gen.GetFingerprint(mol, additionalOutput=ao)
        masks = np.repeat(fp, mol.GetNumAtoms() + 1, axis=0)  # row 0 is the unmasked molecule
        for bit, envs in ao.GetBitInfoMap().items():
            for centre, r in envs:
                atoms = {centre}
                for b in Chem.FindAtomEnvironmentOfRadiusN(mol, r, centre) if r else ():
                    bond = mol.GetBondWithIdx(b)
                    atoms |= {bond.GetBeginAtomIdx(), bond.GetEndAtomIdx()}
                for a in atoms:
                    masks[a + 1, bit] = 0
        n = len(masks)
        mean, _ = self.predict_matrix(np.repeat(desc, n, 0), masks, None if extra is None else np.repeat(extra, n, 0))
        scores = (mean[0, j] - mean[1:, j]).tolist()
        return {"smiles": std.smiles, "endpoint": endpoint, "value": float(mean[0, j]), "atom_scores": scores, "method": "morgan-occlusion"}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("smiles", nargs="+")
    ap.add_argument("--model", required=True)
    ap.add_argument("--endpoint", action="append", help="limit output to these endpoint keys")
    args = ap.parse_args(argv)
    print(json.dumps(Predictor(args.model).predict(args.smiles, args.endpoint), indent=2))


if __name__ == "__main__":
    main()
