"""RDKit 3D conformers for docking: ETKDG embedding, MMFF optimisation."""

from __future__ import annotations

from functools import lru_cache

from rdkit import Chem
from rdkit.Chem import AllChem

from app.chem.limits import VIEW_LARGE_HEAVY, VIEW_MAX_HEAVY


class ConformerError(ValueError):
    pass


def embed(smiles: str, seed: int = 42, max_attempts: int = 5) -> Chem.Mol:
    """Hydrogens added, ETKDGv3 embedding, MMFF (fallback UFF) optimisation. Deterministic per seed."""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ConformerError("cannot parse SMILES")
    large = mol.GetNumHeavyAtoms() > VIEW_LARGE_HEAVY
    if large:
        max_attempts = 2
    mol = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = seed
    params.maxIterations = 500
    params.useRandomCoords = large  # distance-geometry start fails often on big, floppy structures
    for attempt in range(max_attempts):
        params.randomSeed = seed + attempt
        if AllChem.EmbedMolecule(mol, params) == 0:
            break
    else:
        params.useRandomCoords = True  # last resort for awkward ring systems
        if AllChem.EmbedMolecule(mol, params) != 0:
            raise ConformerError("could not generate a 3D conformer")
    steps = 300 if large else 2000
    try:
        if AllChem.MMFFOptimizeMolecule(mol, maxIters=steps) == -1:
            AllChem.UFFOptimizeMolecule(mol, maxIters=steps)
    except Exception:  # noqa: BLE001
        AllChem.UFFOptimizeMolecule(mol, maxIters=steps)
    return mol


@lru_cache(maxsize=512)
def mol_block(smiles: str) -> str:
    """The relaxed 3D structure as an SDF block, for display. Cached: the same molecule is shown many times."""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ConformerError("cannot parse SMILES")
    if mol.GetNumHeavyAtoms() > VIEW_MAX_HEAVY:
        raise ConformerError(f"too large to show in 3D (more than {VIEW_MAX_HEAVY} heavy atoms); the 2D drawing shows the whole structure")
    return Chem.MolToMolBlock(embed(smiles))
