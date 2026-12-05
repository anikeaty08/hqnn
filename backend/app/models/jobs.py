"""Durable job supertype and one-to-one workflow detail records."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import text, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin, utcnow

JOB_KINDS = frozenset({"batch_screen", "validation", "generation", "docking", "render", "training", "sweep", "report", "retrosynthesis", "agent_run", "purge"})
HEAVY_KINDS = frozenset({"docking", "render", "training", "sweep"})


class Job(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint("status IN ('queued','running','parked','awaiting_approval','succeeded','failed','cancelled')", name="valid_status"),
        CheckConstraint("progress_pct >= 0 AND progress_pct <= 100", name="valid_progress"),
        Index("ix_jobs_owner_created", "owner_id", "created_at"),
        Index("uq_jobs_owner_idempotency", "owner_id", "idempotency_key", unique=True,
              postgresql_where=text("idempotency_key IS NOT NULL"), sqlite_where=text("idempotency_key IS NOT NULL")),  # concurrent duplicates cannot both insert
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    queue: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False, index=True)
    progress_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    result: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(200))
    est_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    actual_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class JobEvent(Base):
    __tablename__ = "job_events"
    __table_args__ = (Index("ix_job_events_user_id", "user_id", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(60), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Upload(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "uploads"
    __table_args__ = (CheckConstraint("size_bytes IS NULL OR size_bytes >= 0", name="nonnegative_size"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    s3_key: Mapped[str] = mapped_column(Text, nullable=False, default="")
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    smiles_column: Mapped[str | None] = mapped_column(String(200))
    counts: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    validation_job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))


class UploadIssue(IdMixin, Base):
    __tablename__ = "upload_issues"
    __table_args__ = (Index("ix_upload_issues_order", "upload_id", "row_no"),)

    upload_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("uploads.id", ondelete="CASCADE"), nullable=False)
    row_no: Mapped[int | None] = mapped_column(Integer)
    severity: Mapped[str] = mapped_column(String(12), nullable=False)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)


class GenerationRun(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "generation_runs"

    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), unique=True, nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    start_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    seed_molecule_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("molecules.id", ondelete="SET NULL"))
    constraint_set_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("constraint_sets.id", ondelete="RESTRICT"), nullable=False)
    target_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("targets.id", ondelete="SET NULL"))
    settings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class GenerationCandidate(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "generation_candidates"
    __table_args__ = (UniqueConstraint("run_id", "molecule_id", name="uq_generation_candidate"),)

    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("generation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    molecule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("molecules.id", ondelete="CASCADE"), nullable=False, index=True)
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    passed_hard: Mapped[bool] = mapped_column(Boolean, nullable=False)
    novelty: Mapped[float | None] = mapped_column(Float)
    already_known: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)
    in_domain: Mapped[bool | None] = mapped_column(Boolean)
    breakdown: Mapped[list] = mapped_column(JSON, default=list, nullable=False)


class DockingRun(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "docking_runs"
    __table_args__ = (UniqueConstraint("job_id", "molecule_id", name="uq_docking_job_molecule"),)

    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    molecule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("molecules.id", ondelete="CASCADE"), nullable=False, index=True)
    target_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("targets.id", ondelete="SET NULL"))
    pdb_id: Mapped[str] = mapped_column(String(4), nullable=False)
    box: Mapped[dict | None] = mapped_column(JSON)
    best_score: Mapped[float | None] = mapped_column(Float)
    pose_uri: Mapped[str | None] = mapped_column(Text)
    contacts: Mapped[list] = mapped_column(JSON, default=list, nullable=False)


class Render(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "renders"

    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), unique=True, nullable=False)
    molecule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("molecules.id", ondelete="CASCADE"), nullable=False, index=True)
    docking_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("docking_runs.id", ondelete="SET NULL"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    settings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    still_uri: Mapped[str | None] = mapped_column(Text)
    video_uri: Mapped[str | None] = mapped_column(Text)


class ExperimentSweep(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "experiment_sweeps"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    varying_param: Mapped[str] = mapped_column(String(40), nullable=False)
    seeds_per_point: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


class SweepPoint(IdMixin, Base):
    __tablename__ = "sweep_points"
    __table_args__ = (UniqueConstraint("sweep_id", "point_index", name="uq_sweep_point_index"),)

    sweep_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("experiment_sweeps.id", ondelete="CASCADE"), nullable=False, index=True)
    point_index: Mapped[int] = mapped_column(Integer, nullable=False)
    param_value: Mapped[str] = mapped_column(String(200), nullable=False)


class TrainingRun(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "training_runs"

    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), unique=True, nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    target_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("targets.id", ondelete="SET NULL"), index=True)
    dataset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("datasets.id", ondelete="SET NULL"))
    property_key: Mapped[str] = mapped_column(ForeignKey("properties.key", ondelete="RESTRICT"), nullable=False)
    feature_map: Mapped[str] = mapped_column(String(40), nullable=False)
    qubits: Mapped[int] = mapped_column(Integer, nullable=False)
    layers: Mapped[int] = mapped_column(Integer, nullable=False)
    entanglement: Mapped[str] = mapped_column(String(40), nullable=False)
    backend: Mapped[str] = mapped_column(String(40), nullable=False)
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    settings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    metrics: Mapped[dict | None] = mapped_column(JSON)
    sweep_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("experiment_sweeps.id", ondelete="SET NULL"), index=True)
    sweep_point_index: Mapped[int | None] = mapped_column(Integer)
    promoted_model_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ml_models.id", ondelete="SET NULL"))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

