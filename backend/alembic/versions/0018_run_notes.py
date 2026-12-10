"""Quantum lab runs get notes.

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def _has_notes() -> bool:
    return "notes" in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("training_runs")}


def upgrade() -> None:
    if not _has_notes():
        op.add_column("training_runs", sa.Column("notes", sa.Text(), nullable=True))


def downgrade() -> None:
    if _has_notes():
        op.drop_column("training_runs", "notes")
