"""The round-by-round generate → validate → predict → score loop, reporting the funnel each round.

    ROUND 2   312 generated → 96 valid → 61 passed hard constraints → 31 scored above threshold

Hard rules reject; soft rules score (always broken down by rule). The optimiser prefers
high-confidence, in-domain candidates over a low-confidence one with the same nominal score — an
unchecked optimiser converges on molecules the model is *confused by* (applicability domain)."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field

from app.chem import constraints as cons
from app.generation.generator import Generator, GraphGA, scratch_population
from app.generation.validation import check

# score(smiles_list) -> one dict per smiles: {"values": {prop: number}, "confidence": 0..1, "in_domain": bool}
Scorer = Callable[[list[str]], list[dict]]
ProgressFn = Callable[[dict], None]

LOW_CONFIDENCE_PENALTY = 0.5  # multiplier on the soft score of out-of-domain candidates


@dataclass(slots=True)
class Candidate:
    smiles: str
    inchikey: str
    round_number: int
    parent: str | None
    values: dict[str, float]
    passed_hard: bool
    soft_score: float | None
    adjusted_score: float
    confidence: float
    in_domain: bool
    explanation: str
    breakdown: list[dict] = field(default_factory=list)


@dataclass(slots=True)
class LoopSettings:
    count: int = 100  # candidates proposed per round
    rounds: int = 5
    keep: int = 20  # parents carried to the next round
    seed: int = 0
    score_threshold: float = 0.5
    patience: int = 2  # stop when the best score has not improved for this many rounds
    min_improvement: float = 1e-3


@dataclass(slots=True)
class LoopResult:
    candidates: list[Candidate]
    funnel: list[dict]
    stopped_because: str
    lineage: list[tuple[str, str, int]]  # (parent smiles, child smiles, round)


def adjusted(ev: cons.Evaluation, confidence: float, in_domain: bool) -> float:
    base = ev.soft_score if ev.soft_score is not None else 1.0
    return base * (1.0 if in_domain else LOW_CONFIDENCE_PENALTY) * (0.5 + 0.5 * max(0.0, min(1.0, confidence)))


def run_loop(
    rules: list[cons.Rule],
    scorer: Scorer,
    settings: LoopSettings,
    seed_smiles: list[str] | None = None,
    library: list[str] | None = None,
    generator: Generator | None = None,
    known_keys: set[str] | None = None,
    on_round: ProgressFn | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> LoopResult:
    rng = random.Random(settings.seed)
    gen = generator or GraphGA()
    known = known_keys or set()
    seen: set[str] = set()
    parents: list[str] = list(seed_smiles or [])
    if seed_smiles:  # the seed itself is not a candidate, but it must not be re-proposed
        for s in seed_smiles:
            check(s, seen)
    else:
        parents = scratch_population(library or [], settings.keep, rng)
    pool: dict[str, Candidate] = {}
    funnel: list[dict] = []
    lineage: list[tuple[str, str, int]] = []
    best, stale, why = -1.0, 0, "round limit"

    for rnd in range(1, settings.rounds + 1):
        if should_cancel and should_cancel():
            why = "cancelled"
            break
        proposed = gen.generate(parents, settings.count, rng) if parents else []
        valid: list[tuple[str, str]] = []
        for smi in proposed:
            c = check(smi, seen)
            if c.reason is None:
                valid.append((c.smiles, c.inchikey))
        scored = scorer([s for s, _ in valid]) if valid else []
        passed = good = 0
        round_cands: list[Candidate] = []
        for (smi, key), sc in zip(valid, scored, strict=True):
            ev = cons.evaluate(rules, sc["values"])
            cand = Candidate(
                smi, key, rnd, None, sc["values"], ev.passed_hard, ev.soft_score, adjusted(ev, sc.get("confidence", 1.0), sc.get("in_domain", True)),
                sc.get("confidence", 1.0), sc.get("in_domain", True), ev.explain(),
                [{"property": r.rule.property_key, "kind": r.rule.kind, "limit": r.rule.limit_text(), "actual": r.actual, "passed": r.passed, "satisfaction": r.satisfaction} for r in ev.results],
            )  # fmt: skip
            if ev.passed_hard:
                passed += 1
                if (ev.soft_score if ev.soft_score is not None else 1.0) >= settings.score_threshold:
                    good += 1
            round_cands.append(cand)
            pool[key] = cand
        top = sorted((c for c in round_cands if c.passed_hard), key=lambda c: -c.adjusted_score)
        round_best = top[0].adjusted_score if top else 0.0
        rec = {"round": rnd, "generated": len(proposed), "valid": len(valid), "passed_hard": passed, "scored": good, "best_score": round(max(best, round_best), 4)}
        funnel.append(rec)
        if on_round:
            on_round(rec)

        carry = sorted(pool.values(), key=lambda c: (c.passed_hard, c.adjusted_score), reverse=True)[: settings.keep]
        new_parents = [c.smiles for c in carry] or parents
        for c in round_cands:
            lineage.append((rng.choice(parents) if parents else "", c.smiles, rnd))
        parents = new_parents

        if round_best > best + settings.min_improvement:
            best, stale = round_best, 0
        else:
            stale += 1
            if stale >= settings.patience:
                why = "converged"
                break

    for c in pool.values():
        c.parent = None
    ranked = sorted(pool.values(), key=lambda c: (c.passed_hard, c.adjusted_score), reverse=True)
    for c in ranked:
        c.explanation = c.explanation if not (c.inchikey in known) else c.explanation + "\nalready known"
    return LoopResult(ranked, funnel, why, lineage)
