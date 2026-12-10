"""Claude-style projects for the assistants: per-project AI instructions and knowledge documents,
project-scoped memory, and a per-user switch for memory.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

EMBEDDING_DIM = 1024


def upgrade() -> None:
    # 0001 builds tables from the current ORM, so on a fresh database all of this may already exist.
    insp = sa.inspect(op.get_bind())
    cols = lambda t: {c["name"] for c in insp.get_columns(t)}  # noqa: E731

    if "ai_instructions" not in cols("projects"):
        op.add_column("projects", sa.Column("ai_instructions", sa.Text(), nullable=True))
    if "memory_enabled" not in cols("users"):
        op.add_column("users", sa.Column("memory_enabled", sa.Boolean(), server_default=sa.true(), nullable=False))
    if "project_id" not in cols("memory_facts"):
        op.add_column("memory_facts", sa.Column("project_id", sa.Uuid(), nullable=True))
        op.create_foreign_key("fk_memory_facts_project_id_projects", "memory_facts", "projects", ["project_id"], ["id"], ondelete="CASCADE")
        op.create_index("ix_memory_facts_project_id", "memory_facts", ["project_id"])

    if not insp.has_table("project_documents"):
        op.create_table(
            "project_documents",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("project_id", sa.Uuid(), nullable=False),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("created_by", sa.Uuid(), nullable=True),
            sa.PrimaryKeyConstraint("id", name="pk_project_documents"),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_project_documents_project_id_projects", ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_project_documents_created_by_users", ondelete="SET NULL"),
        )
        op.create_index("ix_project_documents_project_id", "project_documents", ["project_id"])
    if not insp.has_table("project_document_chunks"):
        op.create_table(
            "project_document_chunks",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("document_id", sa.Uuid(), nullable=False),
            sa.Column("project_id", sa.Uuid(), nullable=False),
            sa.Column("chunk_no", sa.Integer(), nullable=False),
            sa.Column("text", sa.Text(), nullable=False),
            sa.Column("embedding", Vector(EMBEDDING_DIM), nullable=False),
            sa.PrimaryKeyConstraint("id", name="pk_project_document_chunks"),
            sa.UniqueConstraint("document_id", "chunk_no", name="uq_project_document_chunk"),
            sa.ForeignKeyConstraint(["document_id"], ["project_documents.id"], name="fk_project_document_chunks_document_id_project_documents", ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_project_document_chunks_project_id_projects", ondelete="CASCADE"),
        )
        op.create_index("ix_project_document_chunks_document_id", "project_document_chunks", ["document_id"])
        op.create_index("ix_project_document_chunks_project_id", "project_document_chunks", ["project_id"])


def downgrade() -> None:
    op.drop_table("project_document_chunks")
    op.drop_table("project_documents")
    op.drop_index("ix_memory_facts_project_id", table_name="memory_facts")
    op.drop_constraint("fk_memory_facts_project_id_projects", "memory_facts", type_="foreignkey")
    op.drop_column("memory_facts", "project_id")
    op.drop_column("users", "memory_enabled")
    op.drop_column("projects", "ai_instructions")
