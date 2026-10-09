"""Model cards, datasets, property catalogue and immutable prediction evidence."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, JSON, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin


class Property(Base):
    __tablename__ = "properties"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)


class Dataset(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "datasets"

    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    version: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    source: Mapped[str] = mapped_column(String(40), default="public", nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    license: Mapped[str | None] = mapped_column(String(200))
    row_count: Mapped[int | None]


class DatasetProperty(Base):
    __tablename__ = "dataset_properties"

    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), primary_key=True)
    property_key: Mapped[str] = mapped_column(ForeignKey("properties.key", ondelete="RESTRICT"), primary_key=True)


class DatasetLabel(IdMixin, Base):
    __tablename__ = "dataset_labels"
    __table_args__ = (UniqueConstraint("dataset_id", "molecule_id", "property_key", name="uq_dataset_molecule_property"),)

    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    molecule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("molecules.id", ondelete="CASCADE"), nullable=False, index=True)
    property_key: Mapped[str] = mapped_column(ForeignKey("properties.key", ondelete="RESTRICT"), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    split: Mapped[str | None] = mapped_column(String(20))


class MLModel(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "ml_models"
    __table_args__ = (UniqueConstraint("name", "version", name="uq_ml_model_version"),)

    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(40), default="hqnn", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="candidate", nullable=False, index=True)
    artifact_uri: Mapped[str | None] = mapped_column(Text)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    promoted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ModelProperty(Base):
    __tablename__ = "model_properties"

    model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ml_models.id", ondelete="CASCADE"), primary_key=True)
    property_key: Mapped[str] = mapped_column(ForeignKey("properties.key", ondelete="RESTRICT"), primary_key=True)


class ModelDataset(Base):
    __tablename__ = "model_datasets"

    model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ml_models.id", ondelete="CASCADE"), primary_key=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), primary_key=True)
    split: Mapped[str] = mapped_column(String(20), primary_key=True)


class ModelMetric(IdMixin, Base):
    __tablename__ = "model_metrics"
    __table_args__ = (UniqueConstraint("model_id", "metric", "split", name="uq_model_metric_split"),)

    model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ml_models.id", ondelete="CASCADE"), nullable=False, index=True)
    metric: Mapped[str] = mapped_column(String(100), nullable=False)
    split: Mapped[str] = mapped_column(String(20), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)


class PredictionRun(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "prediction_runs"

    molecule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("molecules.id", ondelete="CASCADE"), nullable=False, index=True)
    model_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ml_models.id", ondelete="SET NULL"), index=True)
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), index=True)
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), index=True)
    constraint_set_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("constraint_sets.id", ondelete="SET NULL"))
    in_domain: Mapped[bool | None] = mapped_column(Boolean)
    config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class PredictionValue(IdMixin, Base):
    __tablename__ = "prediction_values"
    __table_args__ = (UniqueConstraint("run_id", "property_key", name="uq_prediction_run_property"),)

    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("prediction_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    property_key: Mapped[str] = mapped_column(ForeignKey("properties.key", ondelete="RESTRICT"), nullable=False)
    value: Mapped[float | None] = mapped_column(Float)
    confidence: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(30), nullable=False)

