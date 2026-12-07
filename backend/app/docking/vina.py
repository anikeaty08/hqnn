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
    poses: list[dict] = field(default_factory=list)  # every pose Vina kept, best first: {"rank", "score", "pdb"}
    mol: Chem.Mol | None = field(default=None, repr=False)  # the docked ligand, one conformer per pose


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
    """Heavy-atom coordinates of the first (best) pose in a PDBQT that may hold several."""
    xyz = []
    for ln in pdbqt.splitlines():
        if ln.startswith("ENDMDL"):
            break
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
        poses = v.poses(n_poses=n_poses)
        pm = PDBQTMolecule(poses, is_dlg=False, skip_typing=True)
        rdmols = RDKitMolCreate.from_pdbqt_mol(pm)
        mol = rdmols[0] if rdmols else None
        if mol is None:
            raise DockingError("could not convert the docked pose")
        ids = [c.GetId() for c in mol.GetConformers()]
        pose_list = [{"rank": i + 1, "score": scores[i] if i < len(scores) else None, "pdb": Chem.MolToPDBBlock(mol, confId=cid)} for i, cid in enumerate(ids)]  # fmt: skip
        return DockResult(
            best_score=scores[0], scores=scores, pose_pdb=pose_list[0]["pdb"], pose_sdf=Chem.MolToMolBlock(mol, confId=ids[0]),
            contacts=prep.contacts(pose_coords_from_pdbqt(poses), self._atoms), box=self.box, exhaustiveness=exhaustiveness, poses_pdbqt=poses,
            poses=pose_list, mol=mol,
        )  # fmt: skip


def dock(
    smiles: str, receptor_pdb: str, box: dict, exhaustiveness: int = 8, n_poses: int = 9, seed: int = 0, cpus: int = 0,
) -> DockResult:
    """Dock one ligand into a protein (prepares the protein each call; use PreparedReceptor for several ligands)."""
    return PreparedReceptor(receptor_pdb, box, seed, cpus).dock(smiles, exhaustiveness, n_poses)


def native_ligand(pdb_text: str, box: dict) -> tuple[str, list[prep.Atom]] | None:
    """The co-crystallised ligand sitting in the docking box (its residue name and atoms), or None."""
    ligs = prep.cocrystal_ligands(prep.parse_pdb(pdb_text))
    if not ligs:
        return None
    centre = np.array(box["center"])
    key, atoms = min(ligs.items(), key=lambda kv: float(np.linalg.norm(np.mean([a.xyz for a in kv[1]], axis=0) - centre)))
    return key[0], atoms


def pose_rmsd(smiles: str, native_atoms: list[prep.Atom], docked: Chem.Mol, conf_id: int = -1) -> float | None:
    """Heavy-atom RMSD (Å) between a docked pose and the crystal ligand, matched atom by atom with symmetry.
    None when the two cannot be matched (different protonation, missing atoms): then there is no honest number to report."""
    from rdkit.Chem import AllChem, rdMolAlign

    template = Chem.MolFromSmiles(smiles)
    if template is None or not native_atoms:
        return None
    block = "\n".join(
        f"HETATM{i + 1:5d} {a.name:<4s} {a.resname:>3s} {a.chain or 'A'}{a.resseq:4d}    {a.xyz[0]:8.3f}{a.xyz[1]:8.3f}{a.xyz[2]:8.3f}  1.00  0.00          {a.element:>2s}"
        for i, a in enumerate(native_atoms)
    ) + "\nEND\n"
    ref = Chem.MolFromPDBBlock(block, removeHs=True, proximityBonding=True)
    if ref is None:
        return None
    try:
        ref = AllChem.AssignBondOrdersFromTemplate(template, ref)
        probe = Chem.RemoveHs(docked)
        return float(rdMolAlign.CalcRMS(probe, ref, prbId=conf_id))
    except Exception:  # noqa: BLE001
        return None


def redock_check(receptor: PreparedReceptor, pdb_text: str, box: dict, smiles_of, exhaustiveness: int = 8) -> dict | None:
    """Dock the structure's own ligand back into it and report how far the top pose lands from the crystal position.
    About 2 Å or less means this setup can be trusted for this site. None when the structure has no usable ligand."""
    found = native_ligand(pdb_text, box)
    if found is None:
        return None
    name, atoms = found
    smiles = smiles_of(name)
    if not smiles:
        return {"ligand": name, "rmsd": None, "reason": "the ligand's structure could not be looked up"}
    res = receptor.dock(smiles, exhaustiveness, n_poses=9)
    rmsds = [pose_rmsd(smiles, atoms, res.mol, c.GetId()) for c in res.mol.GetConformers()]
    if not rmsds or rmsds[0] is None:
        return {"ligand": name, "rmsd": None, "reason": "the docked and crystal ligands could not be matched atom by atom"}
    top = rmsds[0]
    best = min(x for x in rmsds if x is not None)
    return {"ligand": name, "rmsd": round(top, 2), "best_pose_rmsd": round(best, 2), "trusted": top <= 2.0, "score": res.best_score}
