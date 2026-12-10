"""chat_sessions.agent_mode: which agent mode a conversation used (NULL = a plain chat).

Agent conversations live in the same history as chats; the mode is just a property of the session."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001 builds tables from the current ORM, so on a fresh database the column may already exist.
    if "agent_mode" in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("chat_sessions")}:
        return
    op.add_column("chat_sessions", sa.Column("agent_mode", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_sessions", "agent_mode")
