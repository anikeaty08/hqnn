"""A discovery workflow run: the Path's seven steps worked through by the server, saved after every step."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin, utcnow


class WorkflowRun(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "workflow_runs"
    __table_args__ = (Index("ix_workflow_runs_project_created", "project_id", "created_at"),)

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("chat_sessions.id", ondelete="SET NULL"))  # the chat that asked for it
    status: Mapped[str] = mapped_column(String(16), default="running", nullable=False, index=True)  # running | done | cancelled
    state: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # params, per-step status and the data each step produced
    beat: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)  # last sign of life: a stale one is picked up again
    stop_requested: Mapped[bool] = mapped_column(default=False, nullable=False)
