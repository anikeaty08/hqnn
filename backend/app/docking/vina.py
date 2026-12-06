"""AutoDock Vina docking (python bindings) with Meeko ligand/receptor preparation.

Heavy dependencies (`vina`, `meeko`) are imported lazily: the API process never loads them, the
docking worker (AWS Batch, Spot) does."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from rdkit import Chem

from app.chem import conformer
from app.docking import prep


class DockingError(RuntimeError):
    pass


@dataclass(slots=True)
class DockResult:
    best_score: float  # kcal/mol, lower is better
    scores: list[float]
    pose_pdb: str  # best pose as PDB text
    pose_sdf: str
    contacts: list[dict]
    box: dict
    exhaustiveness: int
    poses_pdbqt: str = field(repr=False, default="")


def ligand_pdbqt(smiles: str) -> str:
    try:
        from meeko import MoleculePreparation, PDBQTWriterLegacy
    except ImportError as exc:
        raise DockingError("meeko is required for docking: pip install meeko") from exc
    mol = conformer.embed(smiles)
    setups = MoleculePreparation().prepare(mol)
    pdbqt, ok, err = PDBQTWriterLegacy.write_string(setups[0])
    if not ok:
        raise DockingError(f"ligand preparation failed: {err}")
    return pdbqt


def receptor_pdbqt(clean_pdb: str) -> str:
    """Receptor → PDBQT through Meeko's CLI (adds hydrogens/charges, assigns Vina atom types)."""
    exe = shutil.which("mk_prepare_receptor.py") or shutil.which("mk_prepare_receptor")
    if exe is None:
        raise DockingError("mk_prepare_receptor not found (install meeko)")
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "rec.pdb"
        src.write_text(clean_pdb)
        out = Path(d) / "rec"
        r = subprocess.run([exe, "--read_pdb", str(src), "-o", str(out), "-p", "--allow_bad_res"], capture_output=True, text=True, timeout=300)  # noqa: S603
        f = Path(str(out) + ".pdbqt")
        if r.returncode != 0 or not f.exists():
            raise DockingError(f"receptor preparation failed: {(r.stdout + r.stderr).strip()[-400:]}")  # meeko reports on stdout
        return f.read_text()


def pose_coords_from_pdbqt(pdbqt: str) -> np.ndarray:
    xyz = []
    for ln in pdbqt.splitlines():
        if ln.startswith(("ATOM", "HETATM")) and not ln[12:16].strip().startswith("H"):
            xyz.append((float(ln[30:38]), float(ln[38:46]), float(ln[46:54])))
    return np.array(xyz)


class PreparedReceptor:
    """A protein made ready once: cleaned, converted to PDBQT and its scoring maps built. Every ligand docked into the same
    protein and box then pays only for its own docking (the preparation was 70% of each molecule's time)."""

    def __init__(self, receptor_pdb: str, box: dict, seed: int = 0, cpus: int = 0):
        try:
            from vina import Vina
        except ImportError as exc:
            raise DockingError("vina and meeko are required for docking: pip install vina meeko") from exc
        self.receptor_pdb, self.box = receptor_pdb, box
        self._atoms = prep.parse_pdb(receptor_pdb)
        self._v = Vina(sf_name="vina", cpu=cpus, seed=seed, verbosity=0)
        with tempfile.TemporaryDirectory() as d:  # vina >= 1.2.6 loads the receptor from a file only
            rec = Path(d) / "receptor.pdbqt"
            rec.write_text(receptor_pdbqt(prep.clean_receptor(receptor_pdb)))
            self._v.set_receptor(rigid_pdbqt_filename=str(rec))
        self._v.compute_vina_maps(center=box["center"], box_size=box["size"])

    def dock(self, smiles: str, exhaustiveness: int = 8, n_poses: int = 9) -> DockResult:
        """Dock one ligand. Deterministic for a given seed."""
        try:
            from meeko import PDBQTMolecule, RDKitMolCreate
        except ImportError as exc:
            raise DockingError("vina and meeko are required for docking: pip install vina meeko") from exc
        v = self._v
        v.set_ligand_from_string(ligand_pdbqt(smiles))
        v.dock(exhaustiveness=exhaustiveness, n_poses=n_poses)
        energies = v.energies(n_poses=n_poses)
        scores = [float(e[0]) for e in energies]
        poses = v.poses(n_poses=1)
        pm = PDBQTMolecule(poses, is_dlg=False, skip_typing=True)
        rdmols = RDKitMolCreate.from_pdbqt_mol(pm)
        mol = rdmols[0] if rdmols else None
        if mol is None:
            raise DockingError("could not convert the docked pose")
        return DockResult(
            best_score=scores[0], scores=scores, pose_pdb=Chem.MolToPDBBlock(mol), pose_sdf=Chem.MolToMolBlock(mol),
            contacts=prep.contacts(pose_coords_from_pdbqt(poses), self._atoms), box=self.box, exhaustiveness=exhaustiveness, poses_pdbqt=poses,
        )  # fmt: skip


def dock(
    smiles: str, receptor_pdb: str, box: dict, exhaustiveness: int = 8, n_poses: int = 9, seed: int = 0, cpus: int = 0,
) -> DockResult:
    """Dock one ligand into a protein (prepares the protein each call; use PreparedReceptor for several ligands)."""
    return PreparedReceptor(receptor_pdb, box, seed, cpus).dock(smiles, exhaustiveness, n_poses)
