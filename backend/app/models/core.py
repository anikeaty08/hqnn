"""Identity, project workspace, shared molecule and target records."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, Uuid, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin, utcnow

STAGES = ("new", "screened", "shortlisted", "docked", "lead")


class User(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "users"

    cognito_sub: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(200))
    password_hash: Mapped[str | None] = mapped_column(String(255))  # local email+password accounts only
    memory_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)  # Ask AI may remember facts
    email_alerts: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)  # email when a long job finishes
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Project(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    ai_instructions: Mapped[str | None] = mapped_column(Text)  # what Ask AI and the agent follow in this project's chats and runs
    goal: Mapped[str | None] = mapped_column(Text)  # what the team is trying to find, in their own words
    default_model: Mapped[str | None] = mapped_column(String(100))  # model id from app.ml.serving.catalog; None = the platform default
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class ProjectMember(Base):
    __tablename__ = "project_members"
    __table_args__ = (CheckConstraint("role IN ('owner','editor','viewer')", name="valid_role"),)

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    invited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Molecule(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "molecules"

    inchikey: Mapped[str] = mapped_column(String(27), unique=True, nullable=False, index=True)
    canonical_smiles: Mapped[str] = mapped_column(Text, nullable=False)
    inchi: Mapped[str | None] = mapped_column(Text)
    formula: Mapped[str | None] = mapped_column(String(200))


class ProjectMolecule(IdMixin, Base):
    __tablename__ = "project_molecules"
    __table_args__ = (
        UniqueConstraint("project_id", "molecule_id", name="uq_project_molecule"),
        CheckConstraint("stage IN ('new','screened','shortlisted','docked','lead')", name="valid_stage"),
        CheckConstraint("decision IS NULL OR decision IN ('keep','drop')", name="valid_decision"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    molecule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("molecules.id", ondelete="RESTRICT"), nullable=False, index=True)
    added_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    label: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    stage: Mapped[str] = mapped_column(String(24), default="new", nullable=False)
    # the team's call on this molecule, with the reason, so "why did we drop it?" has an answer later
    decision: Mapped[str | None] = mapped_column(String(8))
    decision_reason: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class StageHistory(IdMixin, Base):
    __tablename__ = "stage_history"

    project_molecule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("project_molecules.id", ondelete="CASCADE"), nullable=False, index=True)
    from_stage: Mapped[str | None] = mapped_column(String(24))
    to_stage: Mapped[str] = mapped_column(String(24), nullable=False)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MoleculeLineage(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "molecule_lineage"
    __table_args__ = (CheckConstraint("parent_molecule_id IS NULL OR parent_molecule_id != child_molecule_id", name="not_self_parent"),)

    parent_molecule_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("molecules.id", ondelete="SET NULL"), index=True)
    child_molecule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("molecules.id", ondelete="CASCADE"), nullable=False, index=True)
    produced_by_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    produced_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    round_number: Mapped[int] = mapped_column(default=0, nullable=False)


class Comment(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "comments"
    __table_args__ = (Index("ix_comments_thread", "project_id", "entity_type", "entity_id", "created_at"),)

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("comments.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Target(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "targets"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    uniprot_id: Mapped[str | None] = mapped_column(String(20), index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    structures: Mapped[list[TargetStructure]] = relationship(back_populates="target", cascade="all, delete-orphan", order_by="TargetStructure.pdb_id", lazy="selectin")


class TargetStructure(IdMixin, Base):
    __tablename__ = "target_structures"
    __table_args__ = (UniqueConstraint("target_id", "pdb_id", name="uq_target_pdb"),)

    target_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("targets.id", ondelete="CASCADE"), nullable=False, index=True)
    pdb_id: Mapped[str] = mapped_column(String(4), nullable=False)
    label: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(40), default="rcsb", nullable=False)
    target: Mapped[Target] = relationship(back_populates="structures")

