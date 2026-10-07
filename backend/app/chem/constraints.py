"""The shared hard/soft constraint evaluator (docs/design/constraints.md).

Hard rules must hold or the molecule is rejected outright. Soft rules carry a weight and combine
into a 0-1 score, always returned *per rule* so "why did this fail" and "what should I change" come
straight from the result rather than from extra inference."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

OPERATORS = ("lt", "lte", "gt", "gte", "range")
KINDS = ("hard", "soft")
DIRECTIONS = ("minimize", "maximize")


class ConstraintError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Rule:
    property_key: str
    kind: str  # hard | soft
    operator: str  # lt lte gt gte range
    value_min: float | None = None
    value_max: float | None = None
    weight: float = 1.0
    direction: str | None = None  # soft only: minimize | maximize
    id: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ConstraintError(f"kind must be one of {KINDS}")
        if self.operator not in OPERATORS:
            raise ConstraintError(f"operator must be one of {OPERATORS}")
        if self.operator in ("lt", "lte") and self.value_max is None:
            raise ConstraintError(f"{self.operator} needs value_max")
        if self.operator in ("gt", "gte") and self.value_min is None:
            raise ConstraintError(f"{self.operator} needs value_min")
        if self.operator == "range":
            if self.value_min is None or self.value_max is None:
                raise ConstraintError("range needs value_min and value_max")
            if self.value_min > self.value_max:
                raise ConstraintError("range: value_min must be <= value_max")
        if self.kind == "hard" and (self.direction is not None):
            raise ConstraintError("direction applies to soft rules only")
        if self.direction is not None and self.direction not in DIRECTIONS:
            raise ConstraintError(f"direction must be one of {DIRECTIONS}")
        if self.weight < 0 or not math.isfinite(self.weight):
            raise ConstraintError("weight must be a non-negative number")

    def limit_text(self) -> str:
        sym = {"lt": "<", "lte": "≤", "gt": ">", "gte": "≥"}
        if self.operator == "range":
            return f"{self.value_min:g} – {self.value_max:g}"
        v = self.value_max if self.operator in ("lt", "lte") else self.value_min
        return f"{sym[self.operator]} {v:g}"


@dataclass(frozen=True, slots=True)
class RuleResult:
    rule: Rule
    actual: float | None
    passed: bool
    satisfaction: float  # 0..1 (hard rules: 1.0 or 0.0)
    reason: str


@dataclass(slots=True)
class Evaluation:
    passed_hard: bool
    soft_score: float | None  # None when the set has no soft rules
    results: list[RuleResult] = field(default_factory=list)

    @property
    def failed_hard(self) -> list[RuleResult]:
        return [r for r in self.results if r.rule.kind == "hard" and not r.passed]

    def explain(self) -> str:
        """Plain-language reason, one line per failed or unmet rule."""
        lines = []
        for r in self.results:
            if not r.passed:
                tag = "must" if r.rule.kind == "hard" else "preferred"
                lines.append(f"{r.rule.property_key}: {r.reason} ({tag} {r.rule.limit_text()})")
        return "\n".join(lines) if lines else "all constraints satisfied"


def holds(rule: Rule, actual: float) -> bool:
    if rule.operator == "lt":
        return actual < rule.value_max  # type: ignore[operator]
    if rule.operator == "lte":
        return actual <= rule.value_max  # type: ignore[operator]
    if rule.operator == "gt":
        return actual > rule.value_min  # type: ignore[operator]
    if rule.operator == "gte":
        return actual >= rule.value_min  # type: ignore[operator]
    return rule.value_min <= actual <= rule.value_max  # type: ignore[operator]


def _distance_outside(rule: Rule, actual: float) -> float:
    """How far `actual` is beyond the limit, in the property's own units (0 if it holds)."""
    if rule.operator in ("lt", "lte"):
        return max(0.0, actual - rule.value_max)  # type: ignore[operator]
    if rule.operator in ("gt", "gte"):
        return max(0.0, rule.value_min - actual)  # type: ignore[operator]
    if actual < rule.value_min:  # type: ignore[operator]
        return rule.value_min - actual  # type: ignore[operator]
    return max(0.0, actual - rule.value_max)  # type: ignore[operator]


def _scale(rule: Rule) -> float:
    """Distance at which a threshold rule's satisfaction reaches 0: the limit's own magnitude
    (or the range width), so 'MW < 500' tolerates 500 more than 'logP < 3' tolerates 3."""
    if rule.operator == "range":
        width = rule.value_max - rule.value_min  # type: ignore[operator]
        return width if width > 0 else max(abs(rule.value_min), 1.0)  # type: ignore[arg-type]
    lim = rule.value_max if rule.operator in ("lt", "lte") else rule.value_min
    return max(abs(lim), 1.0)  # type: ignore[arg-type]


def soft_satisfaction(rule: Rule, actual: float) -> float:
    """1.0 when preferred value is met, decaying linearly to 0 as it is missed. With a direction
    and both anchors, the value is normalised between them (worst=value_min → best=value_max for
    maximise, reversed for minimise), so 'maximise binding' has a meaningful scale."""
    if rule.direction and rule.value_min is not None and rule.value_max is not None and rule.operator == "range":
        span = rule.value_max - rule.value_min
        if span <= 0:
            return 1.0 if holds(rule, actual) else 0.0
        x = (actual - rule.value_min) / span
        x = 1.0 - x if rule.direction == "minimize" else x
        return min(1.0, max(0.0, x))
    return max(0.0, 1.0 - _distance_outside(rule, actual) / _scale(rule))


def evaluate(rules: list[Rule], values: dict[str, float | None]) -> Evaluation:
    """Evaluate every rule against `values` (property_key → number). A missing value fails a hard
    rule (we cannot show it holds) and scores 0 on a soft one."""
    results: list[RuleResult] = []
    for r in rules:
        v = values.get(r.property_key)
        if v is None or (isinstance(v, float) and math.isnan(v)):
            results.append(RuleResult(r, None, False, 0.0, "no value available"))
            continue
        ok = holds(r, v)
        if r.kind == "hard":
            reason = "ok" if ok else f"actual {v:g}"
            results.append(RuleResult(r, v, ok, 1.0 if ok else 0.0, reason))
        else:
            directional = bool(r.direction) and r.operator == "range"
            # A directional rule is a gradient between anchors, so being inside the range is not
            # "satisfied": only the preferred end is. Threshold rules are 1.0 whenever they hold.
            sat = soft_satisfaction(r, v) if directional or not ok else 1.0
            if directional:
                ok = sat >= 0.999
            reason = "ok" if ok else f"actual {v:g}"
            results.append(RuleResult(r, v, ok, sat, reason))
    passed_hard = all(x.passed for x in results if x.rule.kind == "hard")
    soft = [x for x in results if x.rule.kind == "soft"]
    wsum = sum(x.rule.weight for x in soft)
    score = sum(x.rule.weight * x.satisfaction for x in soft) / wsum if soft and wsum > 0 else (1.0 if soft else None)
    return Evaluation(passed_hard, score, results)


def rank_key(ev: Evaluation) -> tuple[int, float]:
    """Sort key for ranking candidates: hard-pass first, then the soft score."""
    return (1 if ev.passed_hard else 0, ev.soft_score if ev.soft_score is not None else 0.0)


def flip_failed_to_objectives(ev: Evaluation) -> list[Rule]:
    """'Send to Generative Studio': turn the rules a molecule failed into generation objectives
    (hard stays hard, soft stays soft) — the real handoff from Predict to the Studio."""
    return [r.rule for r in ev.results if not r.passed]


# Global built-in presets (constraint_sets with project_id NULL).
PRESETS: dict[str, list[Rule]] = {
    "Drug-like": [
        Rule("mol_weight", "hard", "lt", value_max=500.0),
        Rule("logp", "hard", "lt", value_max=5.0),
        Rule("hbd", "hard", "lte", value_max=5.0),
        Rule("hba", "hard", "lte", value_max=10.0),
    ],
    "Oral drug": [
        Rule("mol_weight", "hard", "lt", value_max=500.0),
        Rule("logp", "hard", "lt", value_max=5.0),
        Rule("tpsa", "hard", "lte", value_max=140.0),
        Rule("rotatable_bonds", "hard", "lte", value_max=10.0),
        Rule("qed_exact", "soft", "gte", value_min=0.5, weight=2.0),
        Rule("sa_score", "soft", "lte", value_max=4.0, weight=1.0),
    ],
    "CNS-active": [
        Rule("mol_weight", "hard", "lt", value_max=450.0),
        Rule("tpsa", "hard", "lt", value_max=90.0),
        Rule("hbd", "hard", "lte", value_max=3.0),
        Rule("logp", "soft", "range", value_min=1.0, value_max=4.0, weight=1.0),
    ],
}
