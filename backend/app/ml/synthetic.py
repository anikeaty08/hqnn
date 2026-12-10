"""A small, deterministic, *synthetic* labelled molecule set for tests and smoke runs.

Labels are noisy functions of RDKit descriptors, so models can genuinely learn them, but they are
NOT real measurements. Nothing produced from this module may be reported as a result."""

from __future__ import annotations

import numpy as np
import pandas as pd
from rdkit import Chem
from rdkit.Chem import QED, Crippen, Descriptors

from app.ml import curation, features, splits
from app.ml.pipeline import Prepared
from app.ml.tasks import TASK_KEYS

_FRAGMENTS = ["C", "CC", "CCC", "c1ccccc1", "C(=O)O", "C(=O)N", "O", "N", "Cl", "F", "S", "C#N",
              "c1ccncc1", "C1CCCCC1", "OC", "NC", "C(F)(F)F", "c1ccoc1", "C1CCNCC1", "c1ccsc1"]  # fmt: skip


def random_smiles(n: int, seed: int = 0) -> list[str]:
    rng = np.random.default_rng(seed)
    out: list[str] = []
    seen: set[str] = set()
    while len(out) < n:
        k = int(rng.integers(2, 6))
        frag = [str(rng.choice(_FRAGMENTS)) for _ in range(k)]
        smi = "".join(frag)
        mol = Chem.MolFromSmiles(smi)
        if mol is None or mol.GetNumHeavyAtoms() < 4:
            continue
        can = Chem.MolToSmiles(mol)
        if can not in seen:
            seen.add(can)
            out.append(can)
    return out


def make_prepared(n: int = 300, seed: int = 0) -> Prepared:
    smiles = random_smiles(n, seed)
    rng = np.random.default_rng(seed + 1)
    rows = []
    for s in smiles:
        mol = Chem.MolFromSmiles(s)
        logp, mw, tpsa = Crippen.MolLogP(mol), Descriptors.MolWt(mol), Descriptors.TPSA(mol)
        rows.append({
            "tox21_sr_p53": float(logp + rng.normal(0, 0.7) > 0.5),
            "solubility_logs": -0.4 * logp - 0.005 * mw + rng.normal(0, 0.2),
            "bace_inhibition": float(tpsa + rng.normal(0, 8) > 40),
            "bace_pic50": 5 + 0.02 * tpsa - 0.1 * logp + rng.normal(0, 0.2),
            "qed": QED.qed(mol),
        })
    table = pd.DataFrame(rows)
    for t in TASK_KEYS:
        if t not in table.columns:
            table[t] = np.nan
    table.insert(0, "smiles", smiles)
    table.insert(0, "inchikey", [curation.standardise(s, curation.CurationConfig(canonical_tautomer=False)).inchikey for s in smiles])
    table["scaffold"] = splits.scaffolds_of(smiles)
    desc, fp, ok = features.featurise(smiles)
    assert ok.all()
    manifest = {"content_sha256": "synthetic", "synthetic": True, "n_molecules": len(table)}
    return Prepared(table[["inchikey", "smiles", "scaffold", *TASK_KEYS]], desc, fp, manifest)
