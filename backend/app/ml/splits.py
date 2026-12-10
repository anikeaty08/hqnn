"""Bemis-Murcko scaffold splits (hqnn.md: "random splits flatter every model and are not used").

Whole scaffold groups go to one side only, so test molecules have core structures the model
never saw. Group assignment is seeded (balanced scaffold split, as in Chemprop) so five seeds
give five different, reproducible splits."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class Split:
    train: np.ndarray
    val: np.ndarray
    test: np.ndarray

    def sizes(self) -> tuple[int, int, int]:
        return len(self.train), len(self.val), len(self.test)


def murcko_scaffold(smiles: str, include_chirality: bool = False) -> str:
    """Generic-free Bemis-Murcko scaffold SMILES; acyclic molecules share the '' scaffold."""
    from rdkit import Chem
    from rdkit.Chem.Scaffolds import MurckoScaffold

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError(f"unparseable SMILES: {smiles!r}")
    return MurckoScaffold.MurckoScaffoldSmiles(mol=mol, includeChirality=include_chirality)


def scaffolds_of(smiles: Sequence[str]) -> list[str]:
    return [murcko_scaffold(s) for s in smiles]


def scaffold_split(
    scaffolds: Sequence[str],
    fractions: tuple[float, float, float] = (0.8, 0.1, 0.1),
    seed: int = 0,
) -> Split:
    """Split row indices by scaffold group.

    Large groups (bigger than half the validation or test target) are placed first, in the
    train set, so they cannot starve a small split; the rest are shuffled by `seed`."""
    if abs(sum(fractions) - 1.0) > 1e-6 or any(f < 0 for f in fractions):
        raise ValueError("fractions must be non-negative and sum to 1")
    n = len(scaffolds)
    if n == 0:
        empty = np.array([], dtype=int)
        return Split(empty, empty, empty)

    groups: dict[str, list[int]] = defaultdict(list)
    for i, s in enumerate(scaffolds):
        groups[s].append(i)

    train_n, val_n = fractions[0] * n, fractions[1] * n
    test_n = fractions[2] * n
    big = [g for g in groups.values() if len(g) > max(val_n, test_n) / 2]
    small = [g for g in groups.values() if len(g) <= max(val_n, test_n) / 2]
    rng = np.random.default_rng(seed)
    rng.shuffle(small)  # type: ignore[arg-type]
    big.sort(key=len, reverse=True)

    train: list[int] = []
    val: list[int] = []
    test: list[int] = []
    for g in big + small:
        if len(train) + len(g) <= train_n:
            train += g
        elif len(val) + len(g) <= val_n:
            val += g
        else:
            test += g
    return Split(np.array(sorted(train)), np.array(sorted(val)), np.array(sorted(test)))


def assert_no_scaffold_leakage(scaffolds: Sequence[str], split: Split) -> None:
    sets = [{scaffolds[i] for i in part} for part in (split.train, split.val, split.test)]
    for a, b, name in ((0, 1, "train/val"), (0, 2, "train/test"), (1, 2, "val/test")):
        both = sets[a] & sets[b]
        if both:
            raise AssertionError(f"scaffold leakage between {name}: {sorted(both)[:3]}")


def subsample_train(train: np.ndarray, fraction: float, seed: int) -> np.ndarray:
    """Small-data regime experiment: keep `fraction` of the training rows (val/test untouched)."""
    if not 0 < fraction <= 1:
        raise ValueError("fraction must be in (0, 1]")
    if fraction == 1:
        return train
    rng = np.random.default_rng(seed)
    k = max(1, int(round(len(train) * fraction)))
    return np.sort(rng.choice(train, size=k, replace=False))
