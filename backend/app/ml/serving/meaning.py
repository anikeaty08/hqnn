"""What each learned endpoint's number means in words, and which direction is good news.

A yes/no endpoint's value is the probability of the dataset's positive class, and "positive" means a
different thing per dataset: toxic for hERG, but *absorbed* for intestinal absorption. So the words and
the good direction are declared per endpoint, never assumed."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Meaning:
    section: str  # safety | absorption | metabolism | properties | activity
    yes: str = ""  # wording when the probability is high (yes/no endpoints)
    no: str = ""
    good: str | None = None  # "high" | "low" | None when neither direction is good or bad
    major: bool = False  # counts on its own towards the verdict


def _m(section, yes="", no="", good=None, major=False):
    return Meaning(section, yes, no, good, major)


SECTIONS = (
    ("safety", "Safety"),
    ("absorption", "Absorption and where it goes"),
    ("metabolism", "Metabolism and clearance"),
    ("properties", "Physical properties"),
    ("activity", "Target activity"),
)

MEANINGS: dict[str, Meaning] = {
    "clintox": _m("safety", "Trial toxicity signal", "No trial toxicity signal", "low", True),
    "herg": _m("safety", "Likely blocks hERG (heart risk)", "Unlikely to block hERG", "low", True),
    "ames": _m("safety", "Likely mutagenic", "Unlikely to be mutagenic", "low", True),
    "dili": _m("safety", "Liver injury risk", "Low liver injury risk", "low", True),
    "carcinogenicity": _m("safety", "Carcinogenicity signal", "No carcinogenicity signal", "low", True),
    "skin_reaction": _m("safety", "May cause skin reactions", "Unlikely to cause skin reactions", "low"),
    "ld50": _m("safety"),
    "hia": _m("absorption", "Well absorbed from the gut", "Poorly absorbed from the gut", "high", True),
    "f20": _m("absorption", "At least 20% reaches the blood", "Less than 20% reaches the blood", "high", True),
    "pampa": _m("absorption", "Crosses membranes well", "Crosses membranes poorly", "high"),
    "pgp": _m("absorption", "Inhibits the P-gp pump", "Does not inhibit P-gp", "low"),
    "bbb": _m("absorption", "Reaches the brain", "Stays out of the brain"),
    "caco2": _m("absorption"),
    "ppb": _m("absorption"),
    "vdss": _m("absorption"),
    "clearance_hepatocyte": _m("metabolism"),
    "clearance_microsome": _m("metabolism"),
    "half_life": _m("metabolism"),
    "solubility_logs": _m("properties"),
    "lipophilicity_logd": _m("properties"),
    "hydration_free_energy": _m("properties"),
    "qed": _m("properties"),
    "bace_inhibition": _m("activity", "Inhibits BACE-1", "Does not inhibit BACE-1"),
    "hiv_inhibition": _m("activity", "Blocks HIV replication", "No HIV activity"),
    "bace_pic50": _m("activity"),
    "davis_affinity": _m("activity"),
    "kiba_affinity": _m("activity"),
}
for _cyp in ("1a2", "2c9", "2c19", "2d6", "3a4"):
    MEANINGS[f"cyp{_cyp}_inhibitor"] = _m("metabolism", f"Inhibits CYP{_cyp.upper()} (drug interaction risk)", f"Does not inhibit CYP{_cyp.upper()}", "low")
for _cyp in ("2c9", "2d6", "3a4"):
    MEANINGS[f"cyp{_cyp}_substrate"] = _m("metabolism", f"Broken down by CYP{_cyp.upper()}", f"Not mainly broken down by CYP{_cyp.upper()}")

HIGH, LOW = 0.65, 0.35  # between these a yes/no endpoint is "borderline"


def meaning(key: str) -> Meaning:
    if key in MEANINGS:
        return MEANINGS[key]
    if key.startswith("tox21_"):
        return _m("safety", "Active in this toxicity assay", "Inactive in this assay", "low")
    return _m("properties")


def read_yes_no(key: str, probability: float) -> tuple[str, str]:
    """(words, tone) for a yes/no endpoint. tone: good | bad | neutral | unsure."""
    m = meaning(key)
    if LOW < probability < HIGH:
        return "Borderline", "unsure"
    positive = probability >= HIGH
    words = (m.yes if positive else m.no) or ("Yes" if positive else "No")
    if m.good is None:
        return words, "neutral"
    return words, "good" if positive == (m.good == "high") else "bad"
