"""RDKit 3D conformers for docking: ETKDG embedding, MMFF optimisation."""

from __future__ import annotations

from functools import lru_cache

from rdkit import Chem
from rdkit.Chem import AllChem


class ConformerError(ValueError):
    pass


def embed(smiles: str, seed: int = 42, max_attempts: int = 5) -> Chem.Mol:
    """Hydrogens added, ETKDGv3 embedding, MMFF (fallback UFF) optimisation. Deterministic per seed."""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ConformerError("cannot parse SMILES")
    mol = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = seed
    params.maxIterations = 500
    for attempt in range(max_attempts):
        params.randomSeed = seed + attempt
        if AllChem.EmbedMolecule(mol, params) == 0:
            break
    else:
        params.useRandomCoords = True  # last resort for awkward ring systems
        if AllChem.EmbedMolecule(mol, params) != 0:
            raise ConformerError("could not generate a 3D conformer")
    try:
        if AllChem.MMFFOptimizeMolecule(mol, maxIters=2000) == -1:
            AllChem.UFFOptimizeMolecule(mol, maxIters=2000)
    except Exception:  # noqa: BLE001
        AllChem.UFFOptimizeMolecule(mol, maxIters=2000)
    return mol


MAX_VIEW_ATOMS = 150


@lru_cache(maxsize=512)
def mol_block(smiles: str) -> str:
    """The relaxed 3D structure as an SDF block, for display. Cached: the same molecule is shown many times."""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ConformerError("cannot parse SMILES")
    if mol.GetNumHeavyAtoms() > MAX_VIEW_ATOMS:
        raise ConformerError(f"too large to show in 3D (more than {MAX_VIEW_ATOMS} heavy atoms)")
    return Chem.MolToMolBlock(embed(smiles))
