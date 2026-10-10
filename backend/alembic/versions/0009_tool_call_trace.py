"""Tool-call traces for Ask AI: which answer a call served and how long it took.

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001 builds tables from the current ORM, so on a fresh database these may already exist.
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("tool_calls")}
    if "message_id" not in cols:
        op.add_column("tool_calls", sa.Column("message_id", sa.Uuid(), nullable=True))
        op.create_foreign_key("fk_tool_calls_message_id_chat_messages", "tool_calls", "chat_messages", ["message_id"], ["id"], ondelete="SET NULL")
        op.create_index("ix_tool_calls_message_id", "tool_calls", ["message_id"])
    if "duration_ms" not in cols:
        op.add_column("tool_calls", sa.Column("duration_ms", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("tool_calls", "duration_ms")
    op.drop_index("ix_tool_calls_message_id", table_name="tool_calls")
    op.drop_constraint("fk_tool_calls_message_id_chat_messages", "tool_calls", type_="foreignkey")
    op.drop_column("tool_calls", "message_id")
