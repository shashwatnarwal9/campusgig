"""Milestone 7: ratings, the source of the derived reputation summary.

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-29

FR-8.6: each party rates the other once per settled contract, 1 to 5.
FR-8.7: the reputation summary is derived from these rows joined to settled
contracts, and is recomputed on every read; nothing derived is stored.

Every rule that can live in the database does (SRS data design rules): the
score range, one rating per rater per contract, no self-rating, "the contract
must be settled" and "rater and ratee are its two parties" (a trigger, since
they read other tables), and append-only, so a rating cannot be edited later
to move someone's reputation.
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ratings",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rater_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ratee_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("score", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["contract_id"], ["contracts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["rater_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ratee_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("contract_id", "rater_id", name="uq_ratings_contract_rater"),
        sa.CheckConstraint("score BETWEEN 1 AND 5", name="ck_ratings_score_range"),
        sa.CheckConstraint("rater_id <> ratee_id", name="ck_ratings_not_self"),
        sa.CheckConstraint(
            "comment IS NULL OR char_length(comment) BETWEEN 1 AND 1000",
            name="ck_ratings_comment_length",
        ),
    )
    op.create_index("ix_ratings_ratee_created", "ratings", ["ratee_id", "created_at"])

    op.execute(
        """
        CREATE FUNCTION check_rating_parties() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE
            contract_state text;
            contract_worker uuid;
            contract_poster uuid;
        BEGIN
            SELECT c.status::text, c.worker_id, g.poster_id
              INTO contract_state, contract_worker, contract_poster
              FROM contracts c JOIN gigs g ON g.id = c.gig_id
             WHERE c.id = NEW.contract_id;
            IF contract_state NOT IN ('RELEASED', 'REFUNDED', 'SPLIT') THEN
                RAISE EXCEPTION 'contract % is not settled, so it cannot be rated',
                    NEW.contract_id USING ERRCODE = 'check_violation';
            END IF;
            IF NOT (
                (NEW.rater_id = contract_worker AND NEW.ratee_id = contract_poster)
                OR (NEW.rater_id = contract_poster AND NEW.ratee_id = contract_worker)
            ) THEN
                RAISE EXCEPTION 'a rating must be between the two parties of contract %',
                    NEW.contract_id USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_ratings_parties
        BEFORE INSERT ON ratings
        FOR EACH ROW EXECUTE FUNCTION check_rating_parties()
        """
    )

    op.execute(
        """
        CREATE FUNCTION reject_rating_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'ratings are append-only'
                USING ERRCODE = 'integrity_constraint_violation';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_ratings_immutable
        BEFORE UPDATE OR DELETE ON ratings
        FOR EACH ROW EXECUTE FUNCTION reject_rating_mutation()
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_ratings_no_truncate
        BEFORE TRUNCATE ON ratings
        FOR EACH STATEMENT EXECUTE FUNCTION reject_rating_mutation()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_ratings_no_truncate ON ratings")
    op.execute("DROP TRIGGER IF EXISTS trg_ratings_immutable ON ratings")
    op.execute("DROP TRIGGER IF EXISTS trg_ratings_parties ON ratings")
    op.execute("DROP FUNCTION IF EXISTS reject_rating_mutation()")
    op.execute("DROP FUNCTION IF EXISTS check_rating_parties()")
    op.drop_index("ix_ratings_ratee_created", table_name="ratings")
    op.drop_table("ratings")
