"""Associate Quantum Lab training runs with an optional project target.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("training_runs")}
    if "target_id" not in columns:
        op.add_column("training_runs", sa.Column("target_id", sa.Uuid(), nullable=True))
    foreign_keys = inspector.get_foreign_keys("training_runs")
    if not any(fk.get("constrained_columns") == ["target_id"] and fk.get("referred_table") == "targets" for fk in foreign_keys):
        op.create_foreign_key("fk_training_runs_target_id_targets", "training_runs", "targets", ["target_id"], ["id"], ondelete="SET NULL")
    indexes = {index["name"] for index in inspector.get_indexes("training_runs")}
    if "ix_training_runs_target_id" not in indexes:
        op.create_index("ix_training_runs_target_id", "training_runs", ["target_id"])


def downgrade() -> None:
    op.drop_index("ix_training_runs_target_id", table_name="training_runs")
    op.drop_constraint("fk_training_runs_target_id_targets", "training_runs", type_="foreignkey")
    op.drop_column("training_runs", "target_id")
