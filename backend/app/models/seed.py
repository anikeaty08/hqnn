"""Idempotent local/test catalog and global constraint presets."""

from __future__ import annotations

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.chem.constraints import PRESETS
from app.ml.tasks import TASKS
from app.models.constraints import ConstraintSet
from app.models.ml import Property
from app.services.constraints import ConstraintService

COMPUTED_PROPERTIES = {
    "mol_weight": ("Molecular weight", "Da", "physicochemical"),
    "logp": ("LogP (Crippen)", "", "physicochemical"),
    "tpsa": ("Topological polar surface area", "Å²", "physicochemical"),
    "hbd": ("H-bond donors", "", "physicochemical"),
    "hba": ("H-bond acceptors", "", "physicochemical"),
    "rotatable_bonds": ("Rotatable bonds", "", "physicochemical"),
    "molar_refractivity": ("Molar refractivity", "", "physicochemical"),
    "ring_count": ("Ring count", "", "physicochemical"),
    "aromatic_rings": ("Aromatic rings", "", "physicochemical"),
    "formal_charge": ("Formal charge", "", "physicochemical"),
    "fraction_csp3": ("Fraction Csp3", "", "physicochemical"),
    "heavy_atoms": ("Heavy atoms", "", "physicochemical"),
    "h_atoms": ("Hydrogen atoms", "", "physicochemical"),
    "carbon_atoms": ("Carbon atoms", "", "physicochemical"),
    "heteroatoms": ("Heteroatoms", "", "physicochemical"),
    "qed_exact": ("QED (computed exactly)", "", "drug_likeness"),
    "sa_score": ("Synthetic accessibility", "", "drug_likeness"),
    "lipinski_violations": ("Lipinski violations", "", "drug_likeness"),
    "pains_alerts": ("PAINS alerts", "", "drug_likeness"),
    "brenk_alerts": ("Brenk alerts", "", "drug_likeness"),
}


async def seed_all(db: AsyncSession) -> None:
    """Seed stable property metadata before constraint presets; safe to call on every local start."""
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        await db.execute(text("select pg_advisory_xact_lock(7311001)"))  # two API tasks starting together must not both seed
    existing = set((await db.execute(select(Property.key))).scalars())
    for task in TASKS:
        if task.key not in existing:
            db.add(Property(key=task.key, display_name=task.name, unit=task.unit,
                            category=task.head.value, kind=task.kind.value))
    for key, (display, unit, category) in COMPUTED_PROPERTIES.items():
        if key not in existing:
            db.add(Property(key=key, display_name=display, unit=unit,
                            category=category, kind="regression"))
    await db.flush()
    await ConstraintService(db).seed_presets()

