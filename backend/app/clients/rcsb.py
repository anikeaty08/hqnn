"""RCSB PDB: protein structures for docking."""

from __future__ import annotations

import re

from app.clients.http import request
from app.core.errors import Invalid, NotFound

PDB_ID = re.compile(r"^[0-9][A-Za-z0-9]{3}$")


def valid_pdb_id(pdb_id: str) -> str:
    if not PDB_ID.match(pdb_id or ""):
        raise Invalid(f"{pdb_id!r} is not a PDB id (a digit followed by three letters/digits)")
    return pdb_id.upper()


async def fetch_pdb(pdb_id: str, client=None) -> str:
    pid = valid_pdb_id(pdb_id)
    r = await request("GET", f"https://files.rcsb.org/download/{pid}.pdb", client=client, timeout=60.0)
    if r.status_code == 404:
        raise NotFound(f"PDB entry {pid} not found")
    r.raise_for_status()
    return r.text


async def fetch_ligand_smiles(comp_id: str, client=None) -> str | None:
    """The SMILES of a ligand in the PDB's chemical component dictionary (for example MK1, indinavir), or None if it has none."""
    cid = re.sub(r"[^A-Za-z0-9]", "", comp_id or "").upper()
    if not cid:
        return None
    r = await request("GET", f"https://data.rcsb.org/rest/v1/core/chemcomp/{cid}", client=client, timeout=30.0)
    if r.status_code != 200:
        return None
    d = r.json()
    smi = (d.get("rcsb_chem_comp_descriptor") or {}).get("smiles")
    if smi:
        return smi
    for x in d.get("pdbx_chem_comp_descriptor") or []:
        if "SMILES" in str(x.get("type", "")).upper() and x.get("descriptor"):
            return x["descriptor"]
    return None
