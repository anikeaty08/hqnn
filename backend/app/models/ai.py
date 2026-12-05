"""Ask AI, resumable Discovery, vector memory and literature records."""

from __future__ import annotations

import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin, utcnow

EMBEDDING_DIM = 1024


class ChatSession(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "chat_sessions"
    __table_args__ = (Index("ix_chat_sessions_user_live", "user_id", "deleted_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    subject_kind: Mapped[str | None] = mapped_column(String(40))
    subject_id: Mapped[uuid.UUID | None] = mapped_column()
    title: Mapped[str | None] = mapped_column(String(200))
    agent_mode: Mapped[str | None] = mapped_column(String(16))  # normal | plan | auto for an agent conversation; NULL for a plain chat
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class ChatMessage(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "chat_messages"
    __table_args__ = (Index("ix_chat_messages_session_created", "session_id", "created_at"),)

    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("chat_messages.id", ondelete="SET NULL"))
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list | None] = mapped_column(JSON)
    confidence: Mapped[str | None] = mapped_column(String(16))
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    steps: Mapped[list | None] = mapped_column(JSON)  # the answer's "Thinking": notes, tools (with what they looked up), re-checks
    thought_ms: Mapped[int | None] = mapped_column(Integer)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class ChatMessageRevision(IdMixin, Base):
    __tablename__ = "chat_message_revisions"
    __table_args__ = (UniqueConstraint("message_id", "revision_no", name="uq_message_revision"),)

    message_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_no: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ToolCall(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "tool_calls"

    session_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("chat_sessions.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("chat_messages.id", ondelete="SET NULL"), index=True)  # the answer it served
    agent_step_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_steps.id", ondelete="CASCADE"), index=True)
    tool: Mapped[str] = mapped_column(String(100), nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    args: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    result: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), default="proposed", nullable=False, index=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentRun(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "agent_runs"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), unique=True)
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    playbook: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="awaiting_plan_approval", nullable=False, index=True)
    budget_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    spent_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    constraint_set_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("constraint_sets.id", ondelete="SET NULL"))
    report_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reports.id", ondelete="SET NULL"))
    parameters: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class AgentStep(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "agent_steps"
    __table_args__ = (UniqueConstraint("agent_run_id", "step_no", name="uq_agent_run_step"),)

    agent_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    step_no: Mapped[int] = mapped_column(Integer, nullable=False)
    tool: Mapped[str] = mapped_column(String(100), nullable=False)
    args: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    needs_approval: Mapped[bool] = mapped_column(default=False, nullable=False)
    est_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    actual_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    est_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    child_job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), index=True)
    result_ref: Mapped[dict | None] = mapped_column(JSON)
    no_progress_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class MemoryFact(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "memory_facts"
    __table_args__ = (Index("ix_memory_facts_user_created", "user_id", "created_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    fact: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM), nullable=False)
    source_session_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("chat_sessions.id", ondelete="SET NULL"))
    # None = personal (recalled everywhere); a project id = learned in that project, recalled only there
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)


class ProjectDocument(IdMixin, CreatedAtMixin, Base):
    """Project knowledge: reference text the members add (notes, assay protocols, a target summary).
    The assistants read it as data, never as instructions; the project's `ai_instructions` are the instructions."""

    __tablename__ = "project_documents"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ProjectDocumentChunk(IdMixin, Base):
    __tablename__ = "project_document_chunks"
    __table_args__ = (UniqueConstraint("document_id", "chunk_no", name="uq_project_document_chunk"),)

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("project_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_no: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM), nullable=False)


class TokenUsage(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "token_usage"
    __table_args__ = (Index("ix_token_usage_user_created", "user_id", "created_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("chat_sessions.id", ondelete="SET NULL"))
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    source: Mapped[str] = mapped_column(String(24), default="ask", server_default="ask", nullable=False)  # ask | relevance | discovery
    tokens_in: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class LiteratureDocument(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "literature_documents"

    pmid: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    doi: Mapped[str | None] = mapped_column(String(300), unique=True, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    journal: Mapped[str | None] = mapped_column(String(300))
    year: Mapped[int | None] = mapped_column(Integer)
    url: Mapped[str | None] = mapped_column(Text)


class LiteratureChunk(IdMixin, Base):
    __tablename__ = "literature_chunks"
    __table_args__ = (UniqueConstraint("document_id", "chunk_no", name="uq_literature_document_chunk"),)

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("literature_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_no: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM), nullable=False)

