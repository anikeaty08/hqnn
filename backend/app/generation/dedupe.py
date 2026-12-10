"""Two candidates with different SMILES can standardise to one stored molecule (tautomers, charge states).
A run keeps one row per molecule, so only the best of them is saved."""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from typing import Any


def best_per_molecule(pairs: Iterable[tuple[Any, Hashable]]) -> list[tuple[Any, Hashable]]:
    """[(candidate, molecule_id)] → one pair per molecule: passing hard rules first, then the higher score.
    The survivors keep their original order."""
    pairs = list(pairs)
    best: dict[Hashable, int] = {}
    for i, (c, mid) in enumerate(pairs):
        j = best.get(mid)
        if j is None or (c.passed_hard, c.adjusted_score) > (pairs[j][0].passed_hard, pairs[j][0].adjusted_score):
            best[mid] = i
    return [pairs[i] for i in sorted(best.values())]
