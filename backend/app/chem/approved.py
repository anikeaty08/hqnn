"""The approved-drug reference library behind "nearest approved drugs" (Predict, Ask AI, the agent tools).

Source: DrugCentral (https://drugcentral.org, Univ. of New Mexico; CC BY-SA 4.0): the structures of drugs
approved by the FDA, EMA, PMDA and other agencies, with their international nonproprietary names.
`build` downloads the file once into `app/data/approved_drugs.csv`, which ships with the app, so nothing
is fetched at runtime and every task sees the same library.

    python -m app.chem.approved build      refresh the CSV from DrugCentral (about 4,000 drugs)
    python -m app.chem.approved count      rows in the shipped CSV"""

from __future__ import annotations

import csv
import io
import sys
import time
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "approved_drugs.csv"
URL = "https://unmtid-dbs.net/download/DrugCentral/2021_09_01/structures.smiles.tsv"
FIELDS = ["name", "smiles", "inchikey", "drugcentral_id", "cas"]
MIN_HEAVY = 6  # a counter-ion or a one-atom entry is not a drug structure to compare against


def _download(tries: int = 4) -> str:
    for i in range(tries):
        try:
            with urllib.request.urlopen(URL, timeout=120) as r:
                return r.read().decode("utf-8")
        except Exception:  # noqa: BLE001 - back off and retry; the last failure is raised
            if i == tries - 1:
                raise
            time.sleep(3 * (i + 1))
    raise RuntimeError("unreachable")


def build(path: Path = DATA, text: str | None = None) -> int:
    from rdkit import Chem, RDLogger
    from rdkit.Chem import inchi
    from rdkit.Chem.MolStandardize import rdMolStandardize

    RDLogger.DisableLog("rdApp.*")
    chooser = rdMolStandardize.LargestFragmentChooser(preferOrganic=True)
    rows, seen = [], set()
    for r in csv.DictReader(io.StringIO(text if text is not None else _download()), delimiter="\t"):
        mol = Chem.MolFromSmiles((r.get("SMILES") or "").strip())
        if mol is None:
            continue
        mol = chooser.choose(mol)  # the active ingredient, not its salt
        if mol.GetNumHeavyAtoms() < MIN_HEAVY:
            continue
        key = inchi.MolToInchiKey(mol)
        if not key or key in seen:
            continue
        seen.add(key)
        name = (r.get("INN") or "").strip().lower() or f"drugcentral {r.get('ID')}"
        rows.append({"name": name, "smiles": Chem.MolToSmiles(mol), "inchikey": key, "drugcentral_id": r.get("ID") or "", "cas": (r.get("CAS_RN") or "").strip()})
    rows.sort(key=lambda x: x["name"])
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build":
        print(f"wrote {build()} approved drugs to {DATA}")
    elif cmd == "count":
        print(sum(1 for _ in DATA.open(encoding="utf-8")) - 1, "drugs")
    else:
        print(__doc__)
