"""Molecules are stored once, keyed on the standardised InChIKey (data-model.md decision 1).
Per-project context (label, notes, stage) lives on `project_molecules`, never on the molecule."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.chem.standardize import standardise_with_stats
from app.core.errors import Invalid, NotFound
from app.models.base import utcnow
from app.models.core import STAGES, Molecule, ProjectMolecule, StageHistory
from app.services import audit

_ = (postgresql, sqlite, func, timedelta)


class MoleculeService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_or_create(self, smiles: str, name: str | None = None) -> Molecule:
        """Standardise, key, and return the shared row (creating it on first sight)."""
        std = standardise_with_stats(smiles.strip())
        if std.error:
            raise Invalid(std.message or "invalid structure", details={"code": std.error})
        existing = (await self.db.execute(select(Molecule).where(Molecule.inchikey == std.inchikey))).scalar_one_or_none()
        if existing:
            if name and not existing.name:
                existing.name = name
            return existing
        from rdkit import Chem
        from rdkit.Chem import inchi, rdMolDescriptors

        mol = Chem.MolFromSmiles(std.smiles)
        row = Molecule(inchikey=std.inchikey, canonical_smiles=std.smiles, inchi=inchi.MolToInchi(mol),
                       formula=rdMolDescriptors.CalcMolFormula(mol), name=name)  # fmt: skip
        self.db.add(row)
        try:
            async with self.db.begin_nested():
                await self.db.flush()
        except IntegrityError:  # a concurrent request inserted the same molecule first
            if row in self.db:
                self.db.expunge(row)
            return (await self.db.execute(select(Molecule).where(Molecule.inchikey == std.inchikey))).scalar_one()
        return row

    async def get(self, molecule_id: uuid.UUID) -> Molecule:
        m = (await self.db.execute(select(Molecule).where(Molecule.id == molecule_id))).scalar_one_or_none()
        if m is None:
            raise NotFound("molecule not found")
        return m

    async def add_to_project(self, project_id: uuid.UUID, molecule_id: uuid.UUID, user_id: uuid.UUID | None,
                             label: str | None = None, notes: str | None = None) -> ProjectMolecule:  # fmt: skip
        row = (await self.db.execute(select(ProjectMolecule).where(ProjectMolecule.project_id == project_id,
                                                                    ProjectMolecule.molecule_id == molecule_id))).scalar_one_or_none()  # fmt: skip
        if row is not None:
            if row.deleted_at is not None:  # re-adding a trashed molecule restores it
                row.deleted_at = None
                await audit.record(self.db, user_id, "project_molecule", row.id, "restore")
            return row
        row = ProjectMolecule(project_id=project_id, molecule_id=molecule_id, added_by=user_id, label=label, notes=notes, stage="new")
        self.db.add(row)
        await self.db.flush()
        self.db.add(StageHistory(project_molecule_id=row.id, from_stage=None, to_stage="new", changed_by=user_id, changed_at=utcnow()))
        await audit.record(self.db, user_id, "project_molecule", row.id, "create", after={"molecule_id": str(molecule_id)})
        return row

    async def set_stage(self, project_id: uuid.UUID, molecule_id: uuid.UUID, to_stage: str, user_id: uuid.UUID | None) -> ProjectMolecule:
        """The backend of a Discovery Board drag: update `stage`, write a `stage_history` row.
        `user_id` None = automatic transition (e.g. screened the moment a prediction exists)."""
        if to_stage not in STAGES:
            raise Invalid(f"stage must be one of {STAGES}")
        pm = (await self.db.execute(select(ProjectMolecule).where(
            ProjectMolecule.project_id == project_id, ProjectMolecule.molecule_id == molecule_id, ProjectMolecule.deleted_at.is_(None)))).scalar_one_or_none()  # fmt: skip
        if pm is None:
            raise NotFound("molecule is not in this project")
        if pm.stage == to_stage:
            return pm
        self.db.add(StageHistory(project_molecule_id=pm.id, from_stage=pm.stage, to_stage=to_stage, changed_by=user_id, changed_at=utcnow()))
        await audit.record(self.db, user_id, "project_molecule", pm.id, "stage", before={"stage": pm.stage}, after={"stage": to_stage})
        pm.stage = to_stage
        return pm

    async def advance_if_earlier(self, project_id: uuid.UUID, molecule_id: uuid.UUID, to_stage: str) -> None:
        """Automatic forward-only transition (never drags a lead back to 'screened')."""
        pm = (await self.db.execute(select(ProjectMolecule).where(ProjectMolecule.project_id == project_id, ProjectMolecule.molecule_id == molecule_id))).scalar_one_or_none()  # fmt: skip
        if pm is not None and STAGES.index(to_stage) > STAGES.index(pm.stage):
            await self.set_stage(project_id, molecule_id, to_stage, None)
