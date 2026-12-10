"""The top of a Molecule Report: a verdict, how far to trust it, and what to do next. Pure functions over
the report's own numbers, so the headline never says anything the table below does not."""

from __future__ import annotations

from app.ml.serving.meaning import SECTIONS, meaning

TOX21_MIN = 3  # single assay hits are common; this many together is worth a headline


def sections(predictions: dict[str, dict]) -> list[dict]:
    """Prediction keys grouped for display, concerns first inside each group."""
    order = {"bad": 0, "unsure": 1, "good": 2, "neutral": 3, None: 3}
    out = []
    for sid, title in SECTIONS:
        keys = [k for k in predictions if meaning(k).section == sid]
        if keys:
            keys.sort(key=lambda k: (order[predictions[k].get("tone")], predictions[k]["name"]))
            out.append({"id": sid, "title": title, "keys": keys, "concerns": sum(predictions[k].get("tone") == "bad" for k in keys)})
    return out


def _solid(p: dict) -> bool:
    return p.get("confidence_label") != "low"


def trust(predictions: dict[str, dict], in_domain: bool | None, size: str | None) -> dict:
    reasons: list[str] = []
    level = "high"
    if size == "beyond":
        level, reasons = "low", ["The molecule is larger than anything the model learned from"]
    elif size == "large":
        level, reasons = "medium", ["The model saw few molecules this large"]
    if in_domain is False:
        level = "low"
        if size != "beyond":
            reasons.append("It is unlike the molecules the model learned from")
    low = sum(not _solid(p) for p in predictions.values())
    if predictions and low > len(predictions) / 3:
        level = "low"
        reasons.append(f"{low} of {len(predictions)} predictions have low confidence")
    if not reasons:
        reasons = ["It resembles the molecules the model learned from"]
    return {"level": level, "reasons": reasons}


def verdict(predictions: dict[str, dict], in_domain: bool | None, size: str | None, constraints: dict | None) -> dict | None:
    if not predictions:
        return None
    t = trust(predictions, in_domain, size)
    concerns = [p["reading"] for k, p in predictions.items() if p.get("tone") == "bad" and meaning(k).major and _solid(p)]
    assays = sum(1 for k, p in predictions.items() if k.startswith("tox21_") and p.get("tone") == "bad" and _solid(p))
    if assays >= TOX21_MIN:
        concerns.append(f"Active in {assays} toxicity assays")
    strengths = [p["reading"] for k, p in predictions.items() if p.get("tone") == "good" and meaning(k).major and _solid(p)]
    failed = bool(constraints) and not constraints.get("passed_hard", True)

    if t["level"] == "low":
        level, headline = "uncertain", "Too uncertain to judge"
    elif failed:
        level, headline = "concern", "Fails your hard rules"
    elif len(concerns) >= 2:
        level, headline = "concern", f"{len(concerns)} serious concerns"
    elif concerns:
        level, headline = "mixed", "Promising, with one concern"
    else:
        level, headline = "good", "No major concerns predicted"

    steps = {
        "good": ["Shortlist it", "Dock it into your target", "Check it can be made"],
        "mixed": ["Look at the concern below", "Generate variants that avoid it"],
        "concern": ["Generate variants that avoid these", "Drop it and note why"],
        "uncertain": ["Do not decide on these numbers", "Look for measured data or a smaller analogue"],
    }[level]
    return {"level": level, "headline": headline, "concerns": concerns, "strengths": strengths, "trust": t, "next_steps": steps}
