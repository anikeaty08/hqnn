"""Scene description for the Blender renderer: atoms, bonds and optional protein pocket residues,
as plain JSON. Building it needs only RDKit; Blender (bpy) consumes it in a separate process, so the
API/worker never import bpy."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

import numpy as np
from rdkit import Chem

from app.chem import conformer

# CPK colours (RGB 0-1) and van der Waals radii (Å) for the elements drug molecules use.
CPK = {"H": (0.95, 0.95, 0.95), "C": (0.25, 0.25, 0.28), "N": (0.18, 0.31, 0.97), "O": (0.93, 0.15, 0.15), "F": (0.56, 0.88, 0.31),
       "Cl": (0.12, 0.94, 0.12), "Br": (0.65, 0.16, 0.16), "I": (0.58, 0.0, 0.58), "S": (1.0, 0.85, 0.2), "P": (1.0, 0.5, 0.0)}  # fmt: skip
RADIUS = {"H": 1.10, "C": 1.70, "N": 1.55, "O": 1.52, "F": 1.47, "Cl": 1.75, "Br": 1.85, "I": 1.98, "S": 1.80, "P": 1.80}
DEFAULT_COLOR, DEFAULT_RADIUS = (0.7, 0.7, 0.7), 1.6


@dataclass(slots=True)
class SceneAtom:
    element: str
    xyz: tuple[float, float, float]
    color: tuple[float, float, float]
    radius: float
    group: str = "ligand"  # ligand | pocket


@dataclass(slots=True)
class Scene:
    atoms: list[SceneAtom]
    bonds: list[tuple[int, int, int]]  # (i, j, order)
    center: tuple[float, float, float]
    radius: float  # bounding radius, used to frame the camera
    title: str = ""
    meta: dict = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(asdict(self))


def _finish(atoms: list[SceneAtom], bonds: list[tuple[int, int, int]], title: str, meta: dict | None = None) -> Scene:
    xyz = np.array([a.xyz for a in atoms])
    center = xyz.mean(axis=0)
    radius = float(np.linalg.norm(xyz - center, axis=1).max()) + 1.5
    return Scene(atoms, bonds, tuple(round(float(c), 4) for c in center), round(radius, 3), title, meta or {})  # type: ignore[arg-type]


def from_mol(mol: Chem.Mol, title: str = "") -> Scene:
    conf = mol.GetConformer()
    atoms = []
    for a in mol.GetAtoms():
        p = conf.GetAtomPosition(a.GetIdx())
        el = a.GetSymbol()
        atoms.append(SceneAtom(el, (p.x, p.y, p.z), CPK.get(el, DEFAULT_COLOR), RADIUS.get(el, DEFAULT_RADIUS)))
    bonds = [(b.GetBeginAtomIdx(), b.GetEndAtomIdx(), 3 if b.GetIsAromatic() else int(b.GetBondTypeAsDouble())) for b in mol.GetBonds()]
    return _finish(atoms, bonds, title)


def from_smiles(smiles: str, title: str = "") -> Scene:
    return from_mol(conformer.embed(smiles), title or smiles)


def with_pocket(scene: Scene, pocket_atoms: list[tuple[str, tuple[float, float, float]]], max_atoms: int = 400) -> Scene:
    """Add protein atoms (element, xyz) around a docked pose, drawn as a muted wireframe backdrop."""
    atoms = list(scene.atoms)
    for el, xyz in pocket_atoms[:max_atoms]:
        atoms.append(SceneAtom(el, xyz, tuple(c * 0.45 + 0.35 for c in CPK.get(el, DEFAULT_COLOR)), 0.35, "pocket"))  # type: ignore[arg-type]
    return _finish(atoms, scene.bonds, scene.title, {**scene.meta, "pocket_atoms": len(atoms) - len(scene.atoms)})


def pocket_around(pose_xyz: np.ndarray, receptor_atoms, cutoff: float = 6.0) -> list[tuple[str, tuple[float, float, float]]]:
    out = []
    for a in receptor_atoms:
        if a.record == "ATOM" and a.element != "H" and float(np.linalg.norm(np.asarray(pose_xyz) - np.asarray(a.xyz), axis=1).min()) <= cutoff:
            out.append((a.element, a.xyz))
    return out
