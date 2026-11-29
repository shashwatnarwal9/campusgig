"""Milestone 8: takedowns and the audit log.

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-29

FR-8.8: an administrator can take down a prohibited gig (gig_state gains
TAKEN_DOWN; who, when and why are recorded on the gig). The reconciliation
report needs no table: it is computed from the ledger on demand.

NFR-20 / FR-2.8: administrative and money-moving actions are written to
`audit_log` in the same transaction as the action. The log is append-only for
everyone, administrators included: no API edits it and triggers refuse UPDATE,
DELETE and TRUNCATE.
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Not referenced anywhere else in this migration, which ADD VALUE requires.
    op.execute("ALTER TYPE gig_state ADD VALUE IF NOT EXISTS 'TAKEN_DOWN'")

    op.add_column("gigs", sa.Column("takedown_reason", sa.Text(), nullable=True))
    op.add_column(
        "gigs", sa.Column("taken_down_by_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.add_column("gigs", sa.Column("taken_down_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        "fk_gigs_taken_down_by", "gigs", "users", ["taken_down_by_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_check_constraint(
        "ck_gigs_takedown_complete",
        "gigs",
        "(taken_down_at IS NULL) = (taken_down_by_id IS NULL) "
        "AND (taken_down_at IS NULL) = (takedown_reason IS NULL)",
    )

    op.create_table(
        "audit_log",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        # Null when the system acted (the timeout sweeper, the bootstrap CLI).
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("target_type", sa.Text(), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("action ~ '^[A-Z][A-Z_]{2,63}$'", name="ck_audit_log_action"),
        sa.CheckConstraint(
            "target_type ~ '^[a-z][a-z_]{2,63}$'", name="ck_audit_log_target_type"
        ),
    )
    op.create_index("ix_audit_log_created", "audit_log", [sa.text("created_at DESC")])
    op.create_index("ix_audit_log_action_created", "audit_log", ["action", "created_at"])
    op.create_index("ix_audit_log_target", "audit_log", ["target_type", "target_id"])

    op.execute(
        """
        CREATE FUNCTION reject_audit_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'the audit log is append-only'
                USING ERRCODE = 'integrity_constraint_violation';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_log_immutable
        BEFORE UPDATE OR DELETE ON audit_log
        FOR EACH ROW EXECUTE FUNCTION reject_audit_mutation()
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_log_no_truncate
        BEFORE TRUNCATE ON audit_log
        FOR EACH STATEMENT EXECUTE FUNCTION reject_audit_mutation()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_log_no_truncate ON audit_log")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_log_immutable ON audit_log")
    op.execute("DROP FUNCTION IF EXISTS reject_audit_mutation()")
    op.drop_index("ix_audit_log_target", table_name="audit_log")
    op.drop_index("ix_audit_log_action_created", table_name="audit_log")
    op.drop_index("ix_audit_log_created", table_name="audit_log")
    op.drop_table("audit_log")

    op.drop_constraint("ck_gigs_takedown_complete", "gigs", type_="check")
    op.drop_constraint("fk_gigs_taken_down_by", "gigs", type_="foreignkey")
    op.drop_column("gigs", "taken_down_at")
    op.drop_column("gigs", "taken_down_by_id")
    op.drop_column("gigs", "takedown_reason")

    op.execute("UPDATE gigs SET state = 'WITHDRAWN' WHERE state::text = 'TAKEN_DOWN'")
    quoted = "'OPEN', 'CLOSED', 'WITHDRAWN'"
    op.execute("ALTER TYPE gig_state RENAME TO gig_state_old")
    op.execute(f"CREATE TYPE gig_state AS ENUM ({quoted})")
    op.execute("ALTER TABLE gigs ALTER COLUMN state DROP DEFAULT")
    op.execute("ALTER TABLE gigs ALTER COLUMN state TYPE gig_state USING state::text::gig_state")
    op.execute("ALTER TABLE gigs ALTER COLUMN state SET DEFAULT 'OPEN'")
    op.execute("DROP TYPE gig_state_old")
