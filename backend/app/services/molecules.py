"""Molecules are stored once, keyed on the standardised InChIKey (data-model.md decision 1), and shared by
every account. Anything a person writes (label, notes, stage, decision) lives on `project_molecules`,
never on the molecule, or one team would read another's words."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.chem.standardize import standardise_with_stats
from app.core.errors import Invalid, NotFound
from app.models.base import utcnow
from app.models.core import STAGES, Molecule, ProjectMember, ProjectMolecule, StageHistory
from app.services import audit


class MoleculeService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_or_create(self, smiles: str) -> Molecule:
        """Standardise, key, and return the shared row (creating it on first sight)."""
        std = standardise_with_stats(smiles.strip())
        if std.error:
            raise Invalid(std.message or "invalid structure", details={"code": std.error})
        existing = (await self.db.execute(select(Molecule).where(Molecule.inchikey == std.inchikey))).scalar_one_or_none()
        if existing:
            return existing
        from rdkit import Chem
        from rdkit.Chem import inchi, rdMolDescriptors

        mol = Chem.MolFromSmiles(std.smiles)
        row = Molecule(inchikey=std.inchikey, canonical_smiles=std.smiles, inchi=inchi.MolToInchi(mol),
                       formula=rdMolDescriptors.CalcMolFormula(mol))  # fmt: skip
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

    async def label_for(self, user_id: uuid.UUID, molecule_id: uuid.UUID, project_id: uuid.UUID | None = None) -> str | None:
        """What this user's own projects call the molecule (the given project first). Never anyone else's name."""
        q = (select(ProjectMolecule.label).join(ProjectMember, ProjectMember.project_id == ProjectMolecule.project_id)
             .where(ProjectMember.user_id == user_id, ProjectMember.accepted_at.is_not(None), ProjectMolecule.molecule_id == molecule_id,
                    ProjectMolecule.label.is_not(None), ProjectMolecule.deleted_at.is_(None)))
        if project_id:
            q = q.where(ProjectMolecule.project_id == project_id)
        return (await self.db.execute(q.order_by(ProjectMolecule.added_at).limit(1))).scalar_one_or_none()

    async def add_to_project(self, project_id: uuid.UUID, molecule_id: uuid.UUID, user_id: uuid.UUID | None,
                             label: str | None = None, notes: str | None = None) -> ProjectMolecule:  # fmt: skip
        row = (await self.db.execute(select(ProjectMolecule).where(ProjectMolecule.project_id == project_id,
                                                                    ProjectMolecule.molecule_id == molecule_id))).scalar_one_or_none()  # fmt: skip
        label = (label or "").strip()[:200] or None
        if row is not None:
            if label and not row.label:
                row.label = label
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
