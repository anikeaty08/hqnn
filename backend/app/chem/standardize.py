"""Platform-side standardisation: the same steps as training curation (so a molecule has one
InChIKey everywhere), plus the statistics upload validation warns on. Never raises."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.chem.elements import ORGANIC_SUBSET
from app.chem.limits import TAUTOMER_MAX_HEAVY


@dataclass(slots=True)
class Standardised:
    smiles: str = ""
    inchikey: str = ""
    error: str | None = None  # unparseable | standardisation_failed | no_inchikey
    message: str | None = None
    stats: dict = field(default_factory=dict)


def standardise_with_stats(smiles: str, canonical_tautomer: bool = True) -> Standardised:
    from rdkit import Chem, RDLogger
    from rdkit.Chem import Descriptors, inchi
    from rdkit.Chem.MolStandardize import rdMolStandardize

    RDLogger.DisableLog("rdApp.*")
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        # RDKit's reason, captured from its log (the user sees *why*, not just "invalid")
        return Standardised(error="unparseable", message=_parse_reason(smiles))
    try:
        mol = rdMolStandardize.Cleanup(mol)  # disconnects metals, so a metal salt counts as a mixture
        n_frag = len(Chem.GetMolFrags(mol))
        mol = rdMolStandardize.LargestFragmentChooser(preferOrganic=True).choose(mol)
        mol = rdMolStandardize.Uncharger().uncharge(mol)
        if canonical_tautomer and mol.GetNumHeavyAtoms() <= TAUTOMER_MAX_HEAVY:
            te = rdMolStandardize.TautomerEnumerator()
            te.SetRemoveSp3Stereo(False)  # the default drops chirality next to a movable proton: a different drug
            te.SetRemoveBondStereo(False)
            mol = te.Canonicalize(mol)
        Chem.SanitizeMol(mol)
    except Exception as exc:  # noqa: BLE001
        return Standardised(error="standardisation_failed", message=f"could not standardise: {exc}")
    key = inchi.MolToInchiKey(mol)
    if not key:
        return Standardised(error="no_inchikey", message="could not compute an InChIKey")
    elements = {a.GetSymbol() for a in mol.GetAtoms()}
    return Standardised(
        smiles=Chem.MolToSmiles(mol), inchikey=key,
        stats={"non_organic": elements - ORGANIC_SUBSET, "mw": Descriptors.MolWt(mol), "heavy": mol.GetNumHeavyAtoms(), "fragments": n_frag},
    )  # fmt: skip


def _parse_reason(smiles: str) -> str:
    """Re-parse with RDKit's logger redirected to capture its message."""
    import io
    import sys

    from rdkit import Chem, rdBase

    rdBase.LogToPythonStderr()
    old, buf = sys.stderr, io.StringIO()
    sys.stderr = buf
    try:
        Chem.MolFromSmiles(smiles)
    finally:
        sys.stderr = old
    text = buf.getvalue().strip().splitlines()
    reason = next((ln for ln in reversed(text) if ln.strip()), "")
    reason = reason.split("]", 1)[-1].strip() if "]" in reason else reason
    return f"RDKit could not parse this SMILES: {reason}" if reason else "RDKit could not parse this SMILES"
