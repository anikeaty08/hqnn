"""PubChem lookup: name → structure for the Predict input box ("search a drug name")."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

from app.clients.http import request
from app.core.errors import Invalid, NotFound

BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"


@dataclass(frozen=True, slots=True)
class Compound:
    cid: int
    smiles: str
    name: str
    formula: str | None
    iupac_name: str | None


async def lookup_name(name: str, client=None) -> Compound:
    name = name.strip()
    if not name or len(name) > 200:
        raise Invalid("enter a compound name")
    url = f"{BASE}/compound/name/{quote(name, safe='')}/property/CanonicalSMILES,IsomericSMILES,MolecularFormula,IUPACName/JSON"
    r = await request("GET", url, client=client)
    if r.status_code == 404:
        raise NotFound(f"PubChem has no compound named {name!r}")
    r.raise_for_status()
    props = r.json()["PropertyTable"]["Properties"][0]
    smiles = props.get("IsomericSMILES") or props.get("CanonicalSMILES") or props.get("SMILES") or ""
    if not smiles:
        raise NotFound(f"PubChem returned no structure for {name!r}")
    return Compound(int(props["CID"]), smiles, name, props.get("MolecularFormula"), props.get("IUPACName"))


async def lookup_cid(cid: int, client=None) -> Compound:
    r = await request("GET", f"{BASE}/compound/cid/{int(cid)}/property/IsomericSMILES,MolecularFormula,IUPACName/JSON", client=client)
    if r.status_code == 404:
        raise NotFound(f"PubChem has no compound with CID {cid}")
    r.raise_for_status()
    p = r.json()["PropertyTable"]["Properties"][0]
    return Compound(int(p["CID"]), p.get("IsomericSMILES") or p.get("SMILES", ""), str(cid), p.get("MolecularFormula"), p.get("IUPACName"))
