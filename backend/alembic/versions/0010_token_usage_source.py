"""Token usage by source (ask, relevance, discovery), so every model call counts against the allowance.

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001 builds tables from the current ORM, so on a fresh database the column may already exist.
    if "source" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("token_usage")}:
        op.add_column("token_usage", sa.Column("source", sa.String(24), server_default="ask", nullable=False))


def downgrade() -> None:
    op.drop_column("token_usage", "source")
