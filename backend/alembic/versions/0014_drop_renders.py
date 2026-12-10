"""Drop the renders table: server-side Blender renders were removed (the 3D view runs in the browser)."""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "renders" in sa.inspect(op.get_bind()).get_table_names():
        op.drop_table("renders")


def downgrade() -> None:
    pass  # the feature is gone; there is nothing to restore
