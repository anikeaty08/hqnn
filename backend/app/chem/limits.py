"""Size limits for large molecules, in one place. Past these a step either takes a cheaper route or says
plainly that it cannot do it; nothing silently hangs or returns a made-up answer."""

from __future__ import annotations

MAX_SMILES_CHARS = 5000
TAUTOMER_MAX_HEAVY = 120  # tautomer enumeration grows combinatorially; the InChIKey already absorbs most mobile hydrogens
VIEW_MAX_HEAVY = 200  # beyond this a 3D conformer is slow to build and unreadable
VIEW_LARGE_HEAVY = 60  # from here, embed from random coordinates and optimise less
DOCK_MAX_HEAVY = 80
DOCK_MAX_ROTATABLE = 30  # AutoDock Vina's search is unreliable far beyond this


def dock_refusal(smiles: str) -> str | None:
    """Why this molecule cannot be docked, or None when it can."""
    from rdkit import Chem
    from rdkit.Chem import rdMolDescriptors

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return "this structure cannot be read, so it cannot be docked"
    heavy, rotatable = mol.GetNumHeavyAtoms(), rdMolDescriptors.CalcNumRotatableBonds(mol)
    if heavy > DOCK_MAX_HEAVY:
        return f"too large to dock: {heavy} heavy atoms (the limit is {DOCK_MAX_HEAVY}); dock a smaller analogue or the binding fragment"
    if rotatable > DOCK_MAX_ROTATABLE:
        return f"too flexible to dock: {rotatable} rotatable bonds (the limit is {DOCK_MAX_ROTATABLE}); the poses would not be reliable"
    return None
