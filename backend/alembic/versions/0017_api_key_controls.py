"""API keys get an expiry, a permission level, an optional project limit and a use count.
Existing keys keep working: full access, every project, never expiring.

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

COLUMNS = (
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("scope", sa.String(8), server_default="full", nullable=False),
    sa.Column("project_id", sa.Uuid(), nullable=True),
    sa.Column("use_count", sa.Integer(), server_default="0", nullable=False),
    sa.Column("expiry_notified_at", sa.DateTime(timezone=True), nullable=True),
)


def upgrade() -> None:
    have = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("api_keys")}
    for column in COLUMNS:
        if column.name not in have:
            op.add_column("api_keys", column.copy())
            if column.name == "project_id":
                op.create_foreign_key("fk_api_keys_project_id_projects", "api_keys", "projects", ["project_id"], ["id"], ondelete="CASCADE")
                op.create_index("ix_api_keys_project_id", "api_keys", ["project_id"])


def downgrade() -> None:
    have = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("api_keys")}
    for column in reversed(COLUMNS):
        if column.name in have:
            op.drop_column("api_keys", column.name)
