"""Molecules called "Seed analog N" (their seed had no name) are named after the project's target, or the project.

Revision ID: 0025
Revises: 0024
"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    names = set(sa.inspect(bind).get_table_names())
    if not {"project_molecules", "projects", "targets"} <= names:
        return
    projects = bind.execute(sa.text("SELECT DISTINCT project_id FROM project_molecules WHERE label LIKE 'Seed analog %' AND deleted_at IS NULL")).fetchall()
    for (pid,) in projects:
        base = bind.execute(sa.text("SELECT name FROM targets WHERE project_id = :p ORDER BY created_at LIMIT 1"), {"p": pid}).scalar()
        base = (base or bind.execute(sa.text("SELECT name FROM projects WHERE id = :p"), {"p": pid}).scalar() or "").strip()[:60]
        if not base:
            continue
        taken = bind.execute(sa.text("SELECT COUNT(*) FROM project_molecules WHERE project_id = :p AND label LIKE :l"), {"p": pid, "l": base + " analog %"}).scalar() or 0
        rows = bind.execute(sa.text("SELECT id FROM project_molecules WHERE project_id = :p AND label LIKE 'Seed analog %' AND deleted_at IS NULL ORDER BY added_at, id"), {"p": pid}).fetchall()
        for n, (rid,) in enumerate(rows, start=int(taken) + 1):
            bind.execute(sa.text("UPDATE project_molecules SET label = :l WHERE id = :i"), {"l": f"{base} analog {n}", "i": rid})


def downgrade() -> None:
    pass
