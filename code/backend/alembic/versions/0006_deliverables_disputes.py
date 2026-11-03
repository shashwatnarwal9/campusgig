"""Add deliverables, disputes and system-actor contract history.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-03

Deliverables are evidence, so they are append-only like the ledger. A dispute is
opened once per contract and resolved once; after that it is frozen too.
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

dispute_outcome = postgresql.ENUM(
    "RELEASED", "REFUNDED", "SPLIT", name="dispute_outcome", create_type=False
)


def upgrade() -> None:
    # The timeout sweeper moves contracts with no user behind the action.
    op.alter_column("contract_status_history", "actor_id", nullable=True)

    op.create_index(
        "ix_contracts_delivered_confirmation",
        "contracts",
        ["confirmation_deadline"],
        postgresql_where=sa.text("status = 'DELIVERED'"),
    )
    op.create_index(
        "ix_contracts_accepted_deadline",
        "contracts",
        ["deadline"],
        postgresql_where=sa.text("status = 'ACCEPTED'"),
    )

    op.create_table(
        "deliverables",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("uploader_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["contract_id"], ["contracts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploader_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("object_key"),
        sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="ck_deliverables_sha256_hex"),
        sa.CheckConstraint("size_bytes > 0", name="ck_deliverables_size_positive"),
        sa.CheckConstraint(
            "char_length(filename) BETWEEN 1 AND 200", name="ck_deliverables_filename_length"
        ),
    )
    op.create_index(
        "ix_deliverables_contract_created", "deliverables", ["contract_id", "created_at"]
    )

    dispute_outcome.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "disputes",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("raised_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("outcome", dispute_outcome, nullable=True),
        sa.Column("worker_share_paise", sa.BigInteger(), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("resolved_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["contract_id"], ["contracts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["raised_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["resolved_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("contract_id", name="uq_disputes_contract_id"),
        sa.CheckConstraint("char_length(reason) BETWEEN 10 AND 2000", name="ck_disputes_reason"),
        sa.CheckConstraint(
            "(outcome IS NULL) = (resolved_at IS NULL) "
            "AND (outcome IS NULL) = (resolved_by_id IS NULL)",
            name="ck_disputes_resolution_complete",
        ),
        sa.CheckConstraint(
            "(outcome = 'SPLIT') = (worker_share_paise IS NOT NULL)",
            name="ck_disputes_split_share",
        ),
        sa.CheckConstraint(
            "worker_share_paise IS NULL OR worker_share_paise > 0",
            name="ck_disputes_share_positive",
        ),
    )
    op.create_index(
        "ix_disputes_open_created",
        "disputes",
        ["created_at"],
        postgresql_where=sa.text("outcome IS NULL"),
    )

    # --- evidence is append-only ---------------------------------------------
    op.execute(
        """
        CREATE FUNCTION reject_evidence_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'deliverable records are append-only'
                USING ERRCODE = 'integrity_constraint_violation';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_deliverables_immutable
        BEFORE UPDATE OR DELETE ON deliverables
        FOR EACH ROW EXECUTE FUNCTION reject_evidence_mutation()
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_deliverables_no_truncate
        BEFORE TRUNCATE ON deliverables
        FOR EACH STATEMENT EXECUTE FUNCTION reject_evidence_mutation()
        """
    )

    # A dispute may be resolved once; the raised part and a ruling never change.
    op.execute(
        """
        CREATE FUNCTION guard_dispute_update() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' OR OLD.outcome IS NOT NULL
               OR NEW.contract_id IS DISTINCT FROM OLD.contract_id
               OR NEW.raised_by_id IS DISTINCT FROM OLD.raised_by_id
               OR NEW.reason IS DISTINCT FROM OLD.reason
               OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
                RAISE EXCEPTION 'a dispute can only be resolved once and never edited'
                    USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_disputes_guard
        BEFORE UPDATE OR DELETE ON disputes
        FOR EACH ROW EXECUTE FUNCTION guard_dispute_update()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_disputes_guard ON disputes")
    op.execute("DROP FUNCTION IF EXISTS guard_dispute_update()")
    op.execute("DROP TRIGGER IF EXISTS trg_deliverables_no_truncate ON deliverables")
    op.execute("DROP TRIGGER IF EXISTS trg_deliverables_immutable ON deliverables")
    op.execute("DROP FUNCTION IF EXISTS reject_evidence_mutation()")
    op.drop_index("ix_disputes_open_created", table_name="disputes")
    op.drop_table("disputes")
    dispute_outcome.drop(op.get_bind(), checkfirst=True)
    op.drop_index("ix_deliverables_contract_created", table_name="deliverables")
    op.drop_table("deliverables")
    op.drop_index("ix_contracts_accepted_deadline", table_name="contracts")
    op.drop_index("ix_contracts_delivered_confirmation", table_name="contracts")
    # System rows have no actor; they cannot survive the NOT NULL constraint.
    op.execute("ALTER TABLE contract_status_history DISABLE TRIGGER trg_contract_history_immutable")
    op.execute("DELETE FROM contract_status_history WHERE actor_id IS NULL")
    op.execute("ALTER TABLE contract_status_history ENABLE TRIGGER trg_contract_history_immutable")
    op.alter_column("contract_status_history", "actor_id", nullable=False)
