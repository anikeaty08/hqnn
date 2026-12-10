"""Unique (owner, idempotency key) so two concurrent identical requests cannot both create a job.

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

NAME = "uq_jobs_owner_idempotency"


def upgrade() -> None:
    # 0001 builds tables from the current ORM, so on a fresh database the index may already exist.
    if NAME in {i["name"] for i in sa.inspect(op.get_bind()).get_indexes("jobs")}:
        return
    # Existing duplicates would block the index: keep the oldest job per key and clear the key on the rest.
    op.execute(sa.text("""UPDATE jobs SET idempotency_key = NULL WHERE idempotency_key IS NOT NULL AND id NOT IN (
        SELECT DISTINCT ON (owner_id, idempotency_key) id FROM jobs WHERE idempotency_key IS NOT NULL ORDER BY owner_id, idempotency_key, created_at)""")) if op.get_bind().dialect.name == "postgresql" else None
    op.create_index(NAME, "jobs", ["owner_id", "idempotency_key"], unique=True, postgresql_where=sa.text("idempotency_key IS NOT NULL"), sqlite_where=sa.text("idempotency_key IS NOT NULL"))


def downgrade() -> None:
    op.drop_index(NAME, table_name="jobs")
