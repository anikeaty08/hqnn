"""The project as the home of the work: its goal and default model, a keep/drop call with a reason on
each molecule, and names for training runs and sweeps.

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

COLUMNS = (
    ("projects", sa.Column("goal", sa.Text(), nullable=True)),
    ("projects", sa.Column("default_model", sa.String(100), nullable=True)),
    ("project_molecules", sa.Column("decision", sa.String(8), nullable=True)),
    ("project_molecules", sa.Column("decision_reason", sa.Text(), nullable=True)),
    ("project_molecules", sa.Column("decided_by", sa.Uuid(), nullable=True)),
    ("project_molecules", sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True)),
    ("training_runs", sa.Column("name", sa.String(120), nullable=True)),
    ("experiment_sweeps", sa.Column("name", sa.String(120), nullable=True)),
)


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    have = {t: {c["name"] for c in insp.get_columns(t)} for t in {t for t, _ in COLUMNS}}
    for table, column in COLUMNS:
        if column.name not in have[table]:
            op.add_column(table, column.copy())
            if column.name == "decided_by":
                op.create_foreign_key("fk_project_molecules_decided_by_users", table, "users", ["decided_by"], ["id"], ondelete="SET NULL")
            if column.name == "decision":
                op.create_check_constraint("valid_decision", table, "decision IS NULL OR decision IN ('keep','drop')")


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for table, column in reversed(COLUMNS):
        if column.name in {c["name"] for c in insp.get_columns(table)}:
            op.drop_column(table, column.name)  # Postgres drops its constraints with it
