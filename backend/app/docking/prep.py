"""Docking preparation in pure Python (testable without Vina): parse a PDB, find the binding box,
clean the receptor, compute pose-protein contacts."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np

WATER = {"HOH", "WAT", "H2O", "DOD"}
IONS = {"NA", "CL", "K", "MG", "ZN", "CA", "MN", "FE", "CU", "CO", "NI", "CD", "HG", "IOD", "BR", "SO4", "PO4", "GOL", "EDO", "PEG", "ACT", "DMS", "FMT", "TRS", "MPD"}
DEFAULT_BOX = 22.0
MAX_BOX = 40.0


@dataclass(frozen=True, slots=True)
class Atom:
    record: str
    serial: int
    name: str
    resname: str
    chain: str
    resseq: int
    xyz: tuple[float, float, float]
    element: str


def parse_pdb(text: str) -> list[Atom]:
    atoms = []
    for ln in text.splitlines():
        if ln.startswith(("ATOM  ", "HETATM")) and len(ln) >= 54:
            try:
                atoms.append(Atom(ln[:6].strip(), int(ln[6:11]), ln[12:16].strip(), ln[17:20].strip(), ln[21].strip() or "A", int(ln[22:26]),
                                  (float(ln[30:38]), float(ln[38:46]), float(ln[46:54])), (ln[76:78].strip() or ln[12:16].strip()[:1]).upper()))  # fmt: skip
            except ValueError:
                continue
    return atoms


def cocrystal_ligands(atoms: list[Atom]) -> dict[tuple[str, str, int], list[Atom]]:
    """HETATM groups that are neither water nor common crystallisation additives/ions, with enough
    heavy atoms to be a drug-like ligand."""
    groups: dict[tuple[str, str, int], list[Atom]] = defaultdict(list)
    for a in atoms:
        if a.record == "HETATM" and a.resname not in WATER and a.resname not in IONS and a.element != "H":
            groups[(a.resname, a.chain, a.resseq)].append(a)
    return {k: v for k, v in groups.items() if len(v) >= 6}


def box_from_ligand(ligand: list[Atom], padding: float = 8.0) -> dict:
    xyz = np.array([a.xyz for a in ligand])
    center = xyz.mean(axis=0)
    size = np.clip((xyz.max(axis=0) - xyz.min(axis=0)) + 2 * padding, 14.0, MAX_BOX)
    return {"center": [round(float(c), 3) for c in center], "size": [round(float(s), 3) for s in size], "source": "cocrystal_ligand"}


def find_box(pdb_text: str, user_box: dict | None = None, chain: str | None = None) -> dict:
    """User-supplied box wins; otherwise the largest co-crystallised ligand; otherwise a clear error
    (blind docking over a whole protein is slow and unreliable, so we do not silently attempt it)."""
    if user_box:
        c, s = user_box.get("center"), user_box.get("size", [DEFAULT_BOX] * 3)
        if not (c and len(c) == 3 and len(s) == 3):
            raise ValueError("box needs center [x,y,z] and size [x,y,z]")
        if any(float(v) <= 0 or float(v) > MAX_BOX for v in s):
            raise ValueError(f"box sizes must be in (0, {MAX_BOX}] Å")
        return {"center": [float(v) for v in c], "size": [float(v) for v in s], "source": "user"}
    ligs = cocrystal_ligands(parse_pdb(pdb_text))
    if chain:
        ligs = {k: v for k, v in ligs.items() if k[1] == chain}
    if not ligs:
        raise ValueError("no co-crystallised ligand found to define the binding site: provide a box")
    return box_from_ligand(max(ligs.values(), key=len))


def clean_receptor(pdb_text: str, chain: str | None = None) -> str:
    """Protein only: drop waters, ions, additives and ligands (and other chains if one is chosen)."""
    out = []
    first_alt: dict[tuple, str] = {}  # residue -> the alternate location we keep (the first one listed)
    for ln in pdb_text.splitlines():
        if ln.startswith("ATOM  ") and (chain is None or ln[21].strip() == chain):
            alt = ln[16]
            if alt != " ":  # alternate locations: keep one conformer per residue, as most docking tools do
                key = (ln[21], ln[22:27], ln[17:20])
                if first_alt.setdefault(key, alt) != alt:
                    continue
                ln = ln[:16] + " " + ln[17:]
            out.append(ln)
        elif ln.startswith("TER"):
            out.append(ln)
    out.append("END")
    return "\n".join(out) + "\n"


def pocket_pdb(pdb_text: str, center: list[float] | tuple[float, float, float], radius: float = 14.0) -> str:
    """The part of the receptor a viewer needs: every residue with an atom within `radius` Å of the box centre
    (whole residues, protein only, no waters), as PDB text. A full structure is megabytes; the pocket is a few KB."""
    atoms = [a for a in parse_pdb(pdb_text) if a.record == "ATOM" and a.resname not in WATER]
    c = np.asarray(center, dtype=float)
    near = {(a.chain, a.resseq) for a in atoms if float(np.linalg.norm(np.asarray(a.xyz) - c)) <= radius}
    keep = []
    for ln in pdb_text.splitlines():
        if ln.startswith("ATOM  ") and len(ln) >= 26:
            try:
                key = (ln[21].strip() or "A", int(ln[22:26]))
            except ValueError:
                continue
            if key in near and ln[17:20].strip() not in WATER:
                keep.append(ln)
    return "\n".join(keep) + "\nEND\n" if keep else ""


def contacts(pose_xyz: np.ndarray, receptor: list[Atom], cutoff: float = 4.0) -> list[dict]:
    """Residues with any heavy atom within `cutoff` Å of the pose, with the closest distance — the
    "inspect the pose and contacts" panel."""
    prot = [a for a in receptor if a.record == "ATOM" and a.element != "H"]
    if not prot or len(pose_xyz) == 0:
        return []
    pxyz = np.array([a.xyz for a in prot])
    d = np.linalg.norm(pxyz[:, None, :] - np.asarray(pose_xyz)[None, :, :], axis=2)
    best: dict[tuple[str, str, int], float] = {}
    for a, row in zip(prot, d, strict=True):
        m = float(row.min())
        if m <= cutoff:
            k = (a.resname, a.chain, a.resseq)
            best[k] = min(best.get(k, 99.0), m)
    return [{"residue": f"{r}{n}", "chain": c, "distance": round(v, 2)} for (r, c, n), v in sorted(best.items(), key=lambda kv: kv[1])]
