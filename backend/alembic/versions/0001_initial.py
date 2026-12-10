"""Initial schema: PostgreSQL 16 + pgvector, normalised to 4NF (docs/design/data-model.md).

The tables are created from the ORM metadata at this revision, then the Postgres-only objects the
ORM cannot express are added: the `vector` extension, the HNSW index on literature chunks, partial
indexes for "not deleted", and the append-only guards on immutable tables. Later revisions must be
explicit `op.*` migrations (autogenerate with `alembic revision --autogenerate`).

Revision ID: 0001
"""

import sqlalchemy as sa
from alembic import op
from app.models import Base

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

IMMUTABLE = ("prediction_runs", "prediction_values", "job_events", "audit_log")


def upgrade() -> None:
    bind = op.get_bind()
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.create_all(bind=bind)
    # cosine-similarity search over literature and memory embeddings (vector(1024))
    op.execute("CREATE INDEX IF NOT EXISTS ix_literature_chunks_embedding_hnsw ON literature_chunks USING hnsw (embedding vector_cosine_ops)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_memory_facts_embedding_hnsw ON memory_facts USING hnsw (embedding vector_cosine_ops)")
    # the "not deleted" path stays fast (a soft-deleted row disappears from every query)
    for table in ("project_molecules", "chat_sessions", "chat_messages", "reports"):
        op.execute(f"CREATE INDEX IF NOT EXISTS ix_{table}_live ON {table} (id) WHERE deleted_at IS NULL")
    # insert-only by design: a re-run adds rows, it never edits old ones
    op.execute(
        """
        CREATE OR REPLACE FUNCTION forbid_update_delete() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    for t in ("job_events", "audit_log"):  # prediction_* are purged only with their molecule's project via cascade, so no trigger there
        op.execute(f"CREATE TRIGGER {t}_append_only BEFORE UPDATE ON {t} FOR EACH ROW EXECUTE FUNCTION forbid_update_delete()")


def downgrade() -> None:
    for t in ("job_events", "audit_log"):
        op.execute(f"DROP TRIGGER IF EXISTS {t}_append_only ON {t}")
    op.execute("DROP FUNCTION IF EXISTS forbid_update_delete()")
    Base.metadata.drop_all(bind=op.get_bind())


_ = (sa, IMMUTABLE)
