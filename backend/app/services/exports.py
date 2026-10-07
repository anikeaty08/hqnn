"""One export service every result type calls into (research-workspace.md "Worth generalising"):
CSV, SDF, JSON. CSV cells that start with = + - @ are escaped (formula injection)."""

from __future__ import annotations

import json
import uuid

from rdkit import Chem
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.csvsafe import write_csv
from app.core.deps import require_project
from app.core.errors import Invalid
from app.models.core import Molecule, ProjectMolecule
from app.models.ml import PredictionRun, PredictionValue

FORMATS = ("csv", "sdf", "json")


class ExportService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def project_molecules(self, user_id: uuid.UUID, project_id: uuid.UUID, fmt: str, stage: str | None = None) -> tuple[str, str, str]:
        """→ (content, media_type, filename). Latest stored prediction values are included per molecule."""
        if fmt not in FORMATS:
            raise Invalid(f"format must be one of {FORMATS}")
        await require_project(self.db, user_id, project_id, "viewer")
        q = select(ProjectMolecule, Molecule).join(Molecule, Molecule.id == ProjectMolecule.molecule_id).where(ProjectMolecule.project_id == project_id, ProjectMolecule.deleted_at.is_(None))
        if stage:
            q = q.where(ProjectMolecule.stage == stage)
        rows = (await self.db.execute(q.order_by(Molecule.canonical_smiles))).all()
        data = []
        for pm, m in rows:
            run = (await self.db.execute(select(PredictionRun).where(PredictionRun.molecule_id == m.id).order_by(PredictionRun.created_at.desc()).limit(1))).scalar_one_or_none()
            vals = {v.property_key: v.value for v in (await self.db.execute(select(PredictionValue).where(PredictionValue.run_id == run.id))).scalars()} if run else {}
            data.append({"smiles": m.canonical_smiles, "inchikey": m.inchikey, "name": m.name or "", "label": pm.label or "", "notes": pm.notes or "", "stage": pm.stage, "values": vals})
        base = f"project-{project_id}"
        if fmt == "json":
            return json.dumps(data, indent=2, default=str), "application/json", f"{base}.json"
        if fmt == "sdf":
            blocks = []
            for d in data:
                mol = Chem.MolFromSmiles(d["smiles"])
                if mol is None:
                    continue
                mol.SetProp("_Name", d["name"] or d["inchikey"])
                for k in ("inchikey", "label", "stage"):
                    mol.SetProp(k, str(d[k]))
                for k, v in d["values"].items():
                    if v is not None:
                        mol.SetProp(k, f"{v:.6g}")
                blocks.append(Chem.MolToMolBlock(mol) + "".join(f">  <{p}>\n{mol.GetProp(p)}\n\n" for p in mol.GetPropNames()) + "$$$$\n")
            return "".join(blocks), "chemical/x-mdl-sdfile", f"{base}.sdf"
        keys = sorted({k for d in data for k in d["values"]})
        header = ["smiles", "inchikey", "name", "label", "notes", "stage", *keys]
        out = ([d["smiles"], d["inchikey"], d["name"], d["label"], d["notes"], d["stage"], *[d["values"].get(k, "") for k in keys]] for d in data)
        return write_csv(header, out), "text/csv", f"{base}.csv"
