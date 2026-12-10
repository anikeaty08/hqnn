"""A job started by the agent remembers its chat, so the agent can carry on when the job ends.

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    have = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("jobs")}
    if "chat_session_id" not in have:
        op.add_column("jobs", sa.Column("chat_session_id", sa.Uuid(), nullable=True))
        op.create_foreign_key("fk_jobs_chat_session_id_chat_sessions", "jobs", "chat_sessions", ["chat_session_id"], ["id"], ondelete="SET NULL")
        op.create_index("ix_jobs_chat_session_id", "jobs", ["chat_session_id"])
    if "chat_resumed_at" not in have:
        op.add_column("jobs", sa.Column("chat_resumed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    have = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("jobs")}
    if "chat_resumed_at" in have:
        op.drop_column("jobs", "chat_resumed_at")
    if "chat_session_id" in have:
        op.drop_index("ix_jobs_chat_session_id", table_name="jobs")
        op.drop_constraint("fk_jobs_chat_session_id_chat_sessions", "jobs", type_="foreignkey")
        op.drop_column("jobs", "chat_session_id")
