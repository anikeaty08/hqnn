"""Reusable hard/soft molecular constraint sets and immutable evaluations."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin, utcnow


class ConstraintSet(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "constraint_sets"

    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str | None] = mapped_column(String(160))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    rules: Mapped[list[ConstraintRule]] = relationship(back_populates="constraint_set", cascade="all, delete-orphan", order_by="ConstraintRule.id", lazy="selectin")


class ConstraintRule(IdMixin, Base):
    __tablename__ = "constraint_rules"

    constraint_set_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("constraint_sets.id", ondelete="CASCADE"), nullable=False, index=True)
    property_key: Mapped[str] = mapped_column(ForeignKey("properties.key", ondelete="RESTRICT"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    operator: Mapped[str] = mapped_column(String(12), nullable=False)
    value_min: Mapped[float | None] = mapped_column(Float)
    value_max: Mapped[float | None] = mapped_column(Float)
    weight: Mapped[float | None] = mapped_column(Float)
    direction: Mapped[str | None] = mapped_column(String(12))
    constraint_set: Mapped[ConstraintSet] = relationship(back_populates="rules")


class ConstraintEvaluation(IdMixin, Base):
    __tablename__ = "constraint_evaluations"

    constraint_set_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("constraint_sets.id", ondelete="RESTRICT"), nullable=False, index=True)
    molecule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("molecules.id", ondelete="CASCADE"), nullable=False, index=True)
    prediction_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("prediction_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    passed_hard: Mapped[bool] = mapped_column(Boolean, nullable=False)
    soft_score: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ConstraintEvaluationResult(IdMixin, Base):
    __tablename__ = "constraint_evaluation_results"
    __table_args__ = (UniqueConstraint("evaluation_id", "rule_id", name="uq_evaluation_rule"),)

    evaluation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("constraint_evaluations.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("constraint_rules.id", ondelete="RESTRICT"), nullable=False)
    actual_value: Mapped[float | None] = mapped_column(Float)
    passed: Mapped[bool | None] = mapped_column(Boolean)

