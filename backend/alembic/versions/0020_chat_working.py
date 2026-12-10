"""A chat remembers what its running turn is doing, so a closed page can show it again.

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def _has() -> bool:
    return "working" in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("chat_sessions")}


def upgrade() -> None:
    if not _has():
        op.add_column("chat_sessions", sa.Column("working", sa.JSON(), nullable=True))


def downgrade() -> None:
    if _has():
        op.drop_column("chat_sessions", "working")
