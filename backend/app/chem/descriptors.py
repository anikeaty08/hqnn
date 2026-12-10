"""Properties RDKit computes *exactly* (README section 2): physicochemical descriptors,
drug-likeness rule sets, structural alerts, synthetic accessibility, a BOILED-Egg-style
classification. These are never predicted by the HQNN; the QED head is checked against `qed`."""

from __future__ import annotations

from dataclasses import dataclass

from rdkit import Chem, RDConfig
from rdkit.Chem import QED, Crippen, Descriptors, Lipinski, rdMolDescriptors
from rdkit.Chem.FilterCatalog import FilterCatalog, FilterCatalogParams

_PAINS = _BRENK = None


def _catalogs() -> tuple[FilterCatalog, FilterCatalog]:
    global _PAINS, _BRENK
    if _PAINS is None:
        p = FilterCatalogParams()
        p.AddCatalog(FilterCatalogParams.FilterCatalogs.PAINS)
        _PAINS = FilterCatalog(p)
        b = FilterCatalogParams()
        b.AddCatalog(FilterCatalogParams.FilterCatalogs.BRENK)
        _BRENK = FilterCatalog(b)
    return _PAINS, _BRENK  # type: ignore[return-value]


def sa_score(mol: Chem.Mol) -> float | None:
    """Ertl & Schuffenhauer synthetic accessibility (1 easy … 10 hard) from RDKit's contrib dir."""
    import os
    import sys

    path = os.path.join(RDConfig.RDContribDir, "SA_Score")
    if not os.path.isdir(path):
        return None
    if path not in sys.path:
        sys.path.append(path)
    try:
        import sascorer  # type: ignore[import-not-found]

        return float(sascorer.calculateScore(mol))
    except Exception:  # noqa: BLE001
        return None


@dataclass(frozen=True, slots=True)
class RuleSet:
    name: str
    violations: list[str]

    @property
    def passed(self) -> bool:
        return not self.violations


def _rules(d: dict[str, float]) -> list[RuleSet]:
    mw, logp, tpsa = d["mol_weight"], d["logp"], d["tpsa"]
    hbd, hba, rot, mr = d["hbd"], d["hba"], d["rotatable_bonds"], d["molar_refractivity"]
    atoms, rings, charge = d["heavy_atoms"] + d["h_atoms"], d["ring_count"], d["formal_charge"]
    chk = lambda cond, text: [] if cond else [text]  # noqa: E731
    lip = chk(mw <= 500, "MW > 500") + chk(logp <= 5, "LogP > 5") + chk(hbd <= 5, "HBD > 5") + chk(hba <= 10, "HBA > 10")
    ghose = (chk(160 <= mw <= 480, "MW outside 160–480") + chk(-0.4 <= logp <= 5.6, "LogP outside −0.4–5.6")
             + chk(40 <= mr <= 130, "MR outside 40–130") + chk(20 <= atoms <= 70, "atoms outside 20–70"))  # fmt: skip
    veber = chk(rot <= 10, "rotatable bonds > 10") + chk(tpsa <= 140, "TPSA > 140")
    egan = chk(tpsa <= 131.6, "TPSA > 131.6") + chk(logp <= 5.88, "LogP > 5.88")
    muegge = (chk(200 <= mw <= 600, "MW outside 200–600") + chk(-2 <= logp <= 5, "LogP outside −2–5") + chk(tpsa <= 150, "TPSA > 150")
              + chk(rings <= 7, "rings > 7") + chk(d["carbon_atoms"] > 4, "carbons ≤ 4") + chk(d["heteroatoms"] > 1, "heteroatoms ≤ 1")
              + chk(rot <= 15, "rotatable bonds > 15") + chk(hba <= 10, "HBA > 10") + chk(hbd <= 5, "HBD > 5")
              + chk(abs(charge) <= 2, "|formal charge| > 2"))  # fmt: skip
    lead = chk(250 <= mw <= 350, "MW outside 250–350") + chk(logp <= 3.5, "LogP > 3.5") + chk(rot <= 7, "rotatable bonds > 7")
    return [RuleSet("lipinski", lip), RuleSet("ghose", ghose), RuleSet("veber", veber), RuleSet("egan", egan),
            RuleSet("muegge", muegge), RuleSet("lead_likeness", lead)]  # fmt: skip


def boiled_egg(tpsa: float, logp: float) -> dict[str, bool]:
    """Bounding-region approximation of the BOILED-Egg (Daina & Zoete 2016): the white region
    predicts passive GI absorption, the yolk passive BBB penetration. Crippen LogP stands in for
    WLOGP, so treat borderline molecules as uncertain."""
    return {
        "gi_absorbed": 0 < tpsa <= 142 and -2.3 < logp < 6.8,
        "bbb_permeant": 0 < tpsa <= 79 and 0.4 < logp < 6.0,
    }


def compute(mol: Chem.Mol) -> dict:
    """Everything RDKit computes, as `values` (numbers keyed by property key), `rules`, `alerts`
    and `boiled_egg`."""
    values: dict[str, float] = {
        "mol_weight": Descriptors.MolWt(mol),
        "logp": Crippen.MolLogP(mol),
        "tpsa": rdMolDescriptors.CalcTPSA(mol),
        "hbd": float(Lipinski.NumHDonors(mol)),
        "hba": float(Lipinski.NumHAcceptors(mol)),
        "rotatable_bonds": float(Lipinski.NumRotatableBonds(mol)),
        "molar_refractivity": Crippen.MolMR(mol),
        "ring_count": float(rdMolDescriptors.CalcNumRings(mol)),
        "aromatic_rings": float(rdMolDescriptors.CalcNumAromaticRings(mol)),
        "formal_charge": float(Chem.GetFormalCharge(mol)),
        "fraction_csp3": rdMolDescriptors.CalcFractionCSP3(mol),
        "heavy_atoms": float(mol.GetNumHeavyAtoms()),
        "h_atoms": float(sum(a.GetTotalNumHs() for a in mol.GetAtoms())),
        "carbon_atoms": float(sum(1 for a in mol.GetAtoms() if a.GetSymbol() == "C")),
        "heteroatoms": float(sum(1 for a in mol.GetAtoms() if a.GetSymbol() not in ("C", "H"))),
        "qed_exact": QED.qed(mol),  # exact; the learned `qed` head is checked against it
    }
    sa = sa_score(mol)
    if sa is not None:
        values["sa_score"] = sa
    rules = _rules(values)
    pains, brenk = _catalogs()
    alerts = {
        "pains": [e.GetDescription() for e in pains.GetMatches(mol)],
        "brenk": [e.GetDescription() for e in brenk.GetMatches(mol)],
    }
    values["lipinski_violations"] = float(len(rules[0].violations))
    values["pains_alerts"] = float(len(alerts["pains"]))
    values["brenk_alerts"] = float(len(alerts["brenk"]))
    return {
        "values": values,
        "rules": {r.name: {"passed": r.passed, "violations": r.violations} for r in rules},
        "alerts": alerts,
        "boiled_egg": boiled_egg(values["tpsa"], values["logp"]),
    }


COMPUTED_PROPERTIES: dict[str, tuple[str, str, str]] = {  # key → (display name, unit, category)
    "mol_weight": ("Molecular weight", "Da", "physicochemical"),
    "logp": ("LogP (Crippen)", "", "physicochemical"),
    "tpsa": ("Topological polar surface area", "Å²", "physicochemical"),
    "hbd": ("H-bond donors", "", "physicochemical"),
    "hba": ("H-bond acceptors", "", "physicochemical"),
    "rotatable_bonds": ("Rotatable bonds", "", "physicochemical"),
    "molar_refractivity": ("Molar refractivity", "", "physicochemical"),
    "ring_count": ("Ring count", "", "physicochemical"),
    "aromatic_rings": ("Aromatic rings", "", "physicochemical"),
    "formal_charge": ("Formal charge", "", "physicochemical"),
    "fraction_csp3": ("Fraction Csp3", "", "physicochemical"),
    "heavy_atoms": ("Heavy atoms", "", "physicochemical"),
    "h_atoms": ("Hydrogen atoms", "", "physicochemical"),
    "carbon_atoms": ("Carbon atoms", "", "physicochemical"),
    "heteroatoms": ("Heteroatoms", "", "physicochemical"),
    "qed_exact": ("QED (computed exactly)", "", "drug_likeness"),
    "sa_score": ("Synthetic accessibility", "", "drug_likeness"),
    "lipinski_violations": ("Lipinski violations", "", "drug_likeness"),
    "pains_alerts": ("PAINS alerts", "", "drug_likeness"),
    "brenk_alerts": ("Brenk alerts", "", "drug_likeness"),
}


# A computed value and a learned endpoint must never share a key: `prediction_values` is unique on
# (run, property), and the generator merges both into one dict.
from app.ml.tasks import TASK_KEYS as _LEARNED  # noqa: E402

assert not set(COMPUTED_PROPERTIES) & set(_LEARNED), set(COMPUTED_PROPERTIES) & set(_LEARNED)
