"""Structural validation is its own gate (generative-studio.md): generative models produce invalid
structures routinely, so this runs *before* property prediction, with its own count.

Reuses the same RDKit checks as upload validation: parseable, sanitisable, valid valence, no
unwanted substructures, not a duplicate of something already seen this run."""

from __future__ import annotations

from dataclasses import dataclass

from rdkit import Chem
from rdkit.Chem.FilterCatalog import FilterCatalog, FilterCatalogParams

from app.chem.standardize import standardise_with_stats

_PAINS: FilterCatalog | None = None
MAX_HEAVY, MIN_HEAVY = 70, 5


# Chemistry no medicinal chemist would accept; an unchecked optimiser finds them because they game
# computed scores (QED) while being unstable or reactive. Rejected before anything is predicted.
UNWANTED_SMARTS = {
    "thiocarbonyl_ester": "[CX3](=S)[OX2]",
    "thioacid": "[CX3](=O)[SX2;H1]",
    "thioacid_anion": "[CX3](=S)[OX2;H1]",
    "dithiocarbamate_like": "[CX3](=S)[SX2]",
    "disulfide": "[SX2][SX2]",
    "peroxide": "[OX2][OX2]",
    "triazene_chain": "[NX3][NX2]=[NX2]",
    "acyl_halide": "[CX3](=O)[F,Cl,Br,I]",
    "isocyanate": "N=C=O",
    "aldehyde_thio": "[CX3H1](=S)",
}
_UNWANTED = {k: Chem.MolFromSmarts(v) for k, v in UNWANTED_SMARTS.items()}


def _pains() -> FilterCatalog:
    global _PAINS
    if _PAINS is None:
        p = FilterCatalogParams()
        p.AddCatalog(FilterCatalogParams.FilterCatalogs.PAINS)
        _PAINS = FilterCatalog(p)
    return _PAINS


@dataclass(slots=True)
class Checked:
    smiles: str  # standardised
    inchikey: str
    reason: str | None = None  # why it was rejected


def check(smiles: str, seen: set[str]) -> Checked:
    """Mutates `seen` with the InChIKey of accepted structures."""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return Checked("", "", "unparseable")
    if not MIN_HEAVY <= mol.GetNumHeavyAtoms() <= MAX_HEAVY:
        return Checked("", "", "size")
    if len(Chem.GetMolFrags(mol)) > 1:
        return Checked("", "", "fragmented")
    if _pains().HasMatch(mol) or any(mol.HasSubstructMatch(p) for p in _UNWANTED.values()):
        return Checked("", "", "unwanted_substructure")
    std = standardise_with_stats(smiles, canonical_tautomer=False)
    if std.error:
        return Checked("", "", std.error)
    if std.inchikey in seen:
        return Checked("", "", "duplicate")
    seen.add(std.inchikey)
    return Checked(std.smiles, std.inchikey)
