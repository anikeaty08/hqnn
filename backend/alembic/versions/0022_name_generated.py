"""Give the generated molecules that have no name one: "<seed name> analog N".

Revision ID: 0022
Revises: 0021
"""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    names = set(sa.inspect(bind).get_table_names())
    if not {"generation_candidates", "generation_runs", "project_molecules"} <= names:
        return
    rows = bind.execute(sa.text(
        "SELECT pm.id, gr.project_id, gr.seed_molecule_id, gr.created_at FROM project_molecules pm "
        "JOIN generation_candidates gc ON gc.molecule_id = pm.molecule_id "
        "JOIN generation_runs gr ON gr.id = gc.run_id AND gr.project_id = pm.project_id "
        "WHERE (pm.label IS NULL OR pm.label = '') AND pm.deleted_at IS NULL AND gc.passed_hard "
        "ORDER BY gr.created_at, gc.round_number, pm.id"
    )).fetchall()
    seen: set = set()
    counts: dict = {}
    for pm_id, project_id, seed_id, _ in rows:
        if pm_id in seen:
            continue
        seen.add(pm_id)
        base = "Generated"
        if seed_id:
            lab = bind.execute(sa.text("SELECT label FROM project_molecules WHERE project_id = :p AND molecule_id = :m"), {"p": project_id, "m": seed_id}).scalar()
            base = (lab or "Seed").strip()[:60]
        key = (project_id, base)
        counts[key] = counts.get(key, 0) + 1
        bind.execute(sa.text("UPDATE project_molecules SET label = :l WHERE id = :i"), {"l": f"{base} analog {counts[key]}", "i": pm_id})


def downgrade() -> None:
    pass
