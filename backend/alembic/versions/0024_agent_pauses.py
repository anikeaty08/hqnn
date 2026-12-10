"""Agent runs that wait for their owner's token allowance.

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "agent_pauses" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "agent_pauses",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_id", sa.Uuid(), sa.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resume_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("reason", sa.String(200)),
        sa.UniqueConstraint("session_id", name="uq_agent_pauses_session_id"),
    )
    op.create_index("ix_agent_pauses_user_id", "agent_pauses", ["user_id"])
    op.create_index("ix_agent_pauses_resume_at", "agent_pauses", ["resume_at"])


def downgrade() -> None:
    if "agent_pauses" in sa.inspect(op.get_bind()).get_table_names():
        op.drop_table("agent_pauses")
