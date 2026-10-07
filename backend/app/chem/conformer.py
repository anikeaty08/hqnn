"""RDKit 3D conformers for the viewer and the Blender pipeline: ETKDG embedding, MMFF optimisation."""

from __future__ import annotations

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


def to_sdf(mol: Chem.Mol) -> str:
    return Chem.MolToMolBlock(mol) + "$$$$\n"


def to_pdb(mol: Chem.Mol) -> str:
    return Chem.MolToPDBBlock(mol)
