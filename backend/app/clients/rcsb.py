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
