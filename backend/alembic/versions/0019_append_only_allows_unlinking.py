"""Append-only records may lose a link to something deleted; their contents still never change.

Deleting a project or job makes Postgres set the reference on its predictions and job events to NULL.
That is an UPDATE, which the append-only guard refused, so deleting an account or purging a trashed
project failed for anyone with saved predictions.

Revision ID: 0019
Revises: 0018
"""

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

# table -> the references that may be cleared (the ones declared ON DELETE SET NULL)
UNLINKABLE = {
    "prediction_runs": ("project_id", "job_id", "constraint_set_id", "model_id"),
    "prediction_values": (),
    "job_events": ("job_id",),
    "audit_log": ("actor_id",),
}


def _guard(table: str, columns: tuple[str, ...]) -> None:
    args = ", ".join(f"'{c}'" for c in columns)
    op.execute(f"DROP TRIGGER IF EXISTS {table}_append_only ON {table}")
    op.execute(f"CREATE TRIGGER {table}_append_only BEFORE UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION forbid_update_delete({args})")


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute(
        """
        CREATE OR REPLACE FUNCTION forbid_update_delete() RETURNS trigger AS $$
        DECLARE
            was jsonb := to_jsonb(OLD);
            now_is jsonb := to_jsonb(NEW);
            col text;
        BEGIN
            FOREACH col IN ARRAY TG_ARGV LOOP
                IF now_is -> col = 'null'::jsonb THEN
                    was := was - col;
                    now_is := now_is - col;
                END IF;
            END LOOP;
            IF was = now_is THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    for table, columns in UNLINKABLE.items():
        _guard(table, columns)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute(
        """
        CREATE OR REPLACE FUNCTION forbid_update_delete() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    for table in UNLINKABLE:
        _guard(table, ())
