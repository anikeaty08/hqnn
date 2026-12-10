"""Plain language for a structure the models refuse."""

from __future__ import annotations

REJECTIONS = {
    "too_small": ("Too small to score", "has only {heavy} heavy atom(s) after cleaning, and the models are trained on drug-like molecules of at least 3"),
    "too_large": ("Too large to score", "has more than 100 heavy atoms; the models are trained on small molecules"),
    "mol_weight_over_limit": ("Too heavy to score", "is heavier than 1,000 Da; the models are trained on small molecules"),
    "non_organic_element": ("Contains elements the models do not know", "contains elements outside the organic set (C, H, N, O, F, P, S, Cl, Br, I)"),
    "standardisation_failed": ("Could not be cleaned", "could not be standardised, so there is no reliable structure to score"),
    "unparseable": ("Not a valid structure", "could not be read as a chemical structure"),
}  # fmt: skip


def explain_rejection(code: str, typed: str | None, cleaned: str, heavy: int) -> dict:
    """Plain language for a structure the models refuse: what we understood and what to try instead."""
    title, why = REJECTIONS.get(code, ("Cannot be scored", "cannot be scored by the models"))
    parts = [f"The structure {why.format(heavy=heavy)}."]
    if typed and typed.strip() != cleaned:
        parts.insert(0, f"You entered {typed.strip()}. The platform keeps the largest organic fragment of a salt or mixture, which left {cleaned}.")
    hint = ("Its exact properties are still calculated below and you can view and save it. For model predictions, try the active fragment or a smaller analogue."
            if code in ("too_large", "mol_weight_over_limit") else
            "Enter the organic active molecule: a drug name (e.g. caffeine), or a SMILES for the compound itself rather than its salt or an inorganic form.")
    return {"code": code, "title": title, "message": " ".join(parts), "heavy_atoms": heavy, "hint": hint}  # fmt: skip
