"""Prevent edits to immutable prediction evidence while preserving cascade deletion.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("prediction_runs", "prediction_values"):
        trigger = f"{table}_append_only"
        op.execute(f"DROP TRIGGER IF EXISTS {trigger} ON {table}")
        op.execute(f"CREATE TRIGGER {trigger} BEFORE UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION forbid_update_delete()")


def downgrade() -> None:
    for table in ("prediction_runs", "prediction_values"):
        op.execute(f"DROP TRIGGER IF EXISTS {table}_append_only ON {table}")
