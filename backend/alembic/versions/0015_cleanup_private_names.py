"""Privacy and cleanup.

`molecules` rows are shared by every account, so a name stored there showed one person's wording to
everyone with the same structure. Names now live only on `project_molecules.label`; an existing name
moves to the first project that held the molecule (its most likely author) and the column goes.

Also removes tables no code reads or writes: the old Discovery run tables and four link tables.

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

UNUSED = ("agent_steps", "agent_runs", "dataset_properties", "model_datasets", "model_metrics", "model_properties")


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    cols = lambda t: {c["name"] for c in insp.get_columns(t)}  # noqa: E731
    if "name" in cols("molecules"):
        op.execute(
            """
            UPDATE project_molecules SET label = substr(m.name, 1, 200)
            FROM molecules m
            WHERE project_molecules.molecule_id = m.id AND m.name IS NOT NULL AND project_molecules.label IS NULL
              AND project_molecules.id = (SELECT p.id FROM project_molecules p WHERE p.molecule_id = m.id ORDER BY p.added_at, p.id LIMIT 1)
            """
        )
        # that first row may already have a label of its own: keep the old name beside it, as a note
        op.execute(
            """
            UPDATE project_molecules SET notes = coalesce(project_molecules.notes || ' · ', '') || 'Also called ' || m.name
            FROM molecules m
            WHERE project_molecules.molecule_id = m.id AND m.name IS NOT NULL AND project_molecules.label <> substr(m.name, 1, 200)
              AND project_molecules.id = (SELECT p.id FROM project_molecules p WHERE p.molecule_id = m.id ORDER BY p.added_at, p.id LIMIT 1)
            """
        )
        op.drop_column("molecules", "name")
    if "agent_step_id" in cols("tool_calls"):
        op.drop_column("tool_calls", "agent_step_id")
    if "agent_run_id" in cols("reports"):
        op.drop_column("reports", "agent_run_id")
    for table in UNUSED:
        if insp.has_table(table):
            op.drop_table(table)


def downgrade() -> None:
    pass  # nothing reads these any more; a shared name column would bring the leak back
