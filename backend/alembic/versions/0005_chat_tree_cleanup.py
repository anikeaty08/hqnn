"""Chat history as a tree, and remove SDK-written duplicates.

Before this, the Agents SDK session also wrote every run into `chat_messages`: the raw JSON of each
answer (`{"text": ...}`), including drafts a guardrail discarded. Those rows are soft-deleted. User
messages written without a parent are linked to the message before them, so old chats read the same
as a single branch.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE chat_messages SET deleted_at = CURRENT_TIMESTAMP
        WHERE role = 'assistant' AND deleted_at IS NULL AND content LIKE '{"text"%'
        """
    )
    op.execute(
        """
        UPDATE chat_messages AS m SET parent_id = (
            SELECT p.id FROM chat_messages AS p
            WHERE p.session_id = m.session_id AND p.deleted_at IS NULL
              AND (p.created_at < m.created_at OR (p.created_at = m.created_at AND p.id < m.id))
            ORDER BY p.created_at DESC, p.id DESC LIMIT 1
        )
        WHERE m.role = 'user' AND m.parent_id IS NULL AND m.deleted_at IS NULL
        """
    )


def downgrade() -> None:
    pass  # data cleanup only; the removed rows were duplicates
