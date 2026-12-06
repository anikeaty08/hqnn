"""Nearest approved drugs by Morgan/Tanimoto similarity (the Molecule Report's "similar drugs")."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from rdkit import Chem, DataStructs
from rdkit.Chem import rdFingerprintGenerator

DATA = Path(__file__).resolve().parents[1] / "data" / "approved_drugs.csv"
_gen = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)


@dataclass(frozen=True, slots=True)
class Neighbour:
    name: str
    smiles: str
    similarity: float


@lru_cache
def _library() -> list[tuple[str, str, object]]:
    out = []
    with DATA.open() as f:
        for row in csv.DictReader(f):
            mol = Chem.MolFromSmiles(row["smiles"])
            if mol is not None:
                out.append((row["name"], row["smiles"], _gen.GetFingerprint(mol)))
    return out


@lru_cache
def _fingerprints() -> list:
    return [f for _, _, f in _library()]


def nearest(smiles: str, k: int = 5, min_similarity: float = 0.0) -> list[Neighbour]:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return []
    lib = _library()
    sims = DataStructs.BulkTanimotoSimilarity(_gen.GetFingerprint(mol), _fingerprints())  # one C++ pass instead of a Python call per library molecule
    order = sorted((i for i, v in enumerate(sims) if v >= min_similarity), key=lambda i: -sims[i])[:k]
    return [Neighbour(lib[i][0], lib[i][1], sims[i]) for i in order]
