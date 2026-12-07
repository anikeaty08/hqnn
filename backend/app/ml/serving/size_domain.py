"""How far a molecule's size is from what the model learned on.

The similarity check (ensemble.py) compares fragments, so a very large molecule built from familiar pieces
looks "in domain". It is not: size descriptors are clipped to the training range before the network sees
them, so the model reads a 1,500 Da structure like one of the largest it trained on. This module measures
size against the model's own training statistics and lowers the stated confidence to match."""

from __future__ import annotations

from dataclasses import dataclass

LARGE_FLOOR_DA = 550.0  # never call anything lighter than this "large", whatever the training median is
LARGE_FACTOR = 1.7  # times the training median weight
CAPS = {"typical": 1.0, "large": 0.6, "beyond": 0.3}


@dataclass(frozen=True, slots=True)
class SizeCheck:
    level: str  # typical | large | beyond
    mol_weight: float
    typical_weight: float  # the training median
    limit_weight: float  # 99.5th percentile of training: anything heavier was clipped to this

    @property
    def confidence_cap(self) -> float:
        return CAPS[self.level]

    @property
    def message(self) -> str | None:
        if self.level == "typical":
            return None
        head = f"Large molecule ({self.mol_weight:.0f} Da; the model mostly learned from about {self.typical_weight:.0f} Da)."
        if self.level == "large":
            return head + " It saw few molecules this size, so treat the numbers as rough."
        return head + " This is beyond what it was trained on, so do not rely on these numbers."


def check_size(mol_weight: float, training_median: float, training_high: float) -> SizeCheck:
    large_from = max(LARGE_FLOOR_DA, LARGE_FACTOR * training_median)
    if training_high > 0 and mol_weight > training_high:
        level = "beyond"
    elif mol_weight > large_from:
        level = "large"
    else:
        level = "typical"
    return SizeCheck(level, float(mol_weight), float(training_median), float(training_high))


def label_for_confidence(confidence: float) -> str:
    return "high" if confidence >= 0.75 else "medium" if confidence >= 0.45 else "low"
