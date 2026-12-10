"""Store each answer's "Thinking" steps and duration, so history shows what the live chat showed.

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001 builds tables from the current ORM, so on a fresh database these may already exist.
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("chat_messages")}
    if "steps" not in columns:
        op.add_column("chat_messages", sa.Column("steps", sa.JSON(), nullable=True))
    if "thought_ms" not in columns:
        op.add_column("chat_messages", sa.Column("thought_ms", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_messages", "thought_ms")
    op.drop_column("chat_messages", "steps")
