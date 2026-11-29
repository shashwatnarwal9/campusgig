"""Finish Milestones 2 and 3: gig withdrawal, application withdrawal, priced bids.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-29

FR-3.7: a poster may withdraw a gig that has not been awarded (gig_state gains
WITHDRAWN). FR-4.8: an applicant may withdraw an application that has not been
accepted (application_status gains WITHDRAWN). FR-4.9: an applicant may bid an
amount other than the posted budget, and the poster may counter-offer.

Bids are whole paise like every other planned money column. A null bid means
"at the posted budget", so every existing application keeps its meaning.
"""

import sqlalchemy as sa

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ADD VALUE cannot be used in the same transaction that adds it, and nothing
    # below uses the new values, so this migration is safe in one transaction.
    op.execute("ALTER TYPE gig_state ADD VALUE IF NOT EXISTS 'WITHDRAWN'")
    op.execute("ALTER TYPE application_status ADD VALUE IF NOT EXISTS 'WITHDRAWN'")

    op.add_column("applications", sa.Column("bid_paise", sa.BigInteger(), nullable=True))
    op.add_column("applications", sa.Column("counter_paise", sa.BigInteger(), nullable=True))
    op.create_check_constraint(
        "ck_applications_bid_positive", "applications", "bid_paise IS NULL OR bid_paise > 0"
    )
    op.create_check_constraint(
        "ck_applications_counter_positive",
        "applications",
        "counter_paise IS NULL OR counter_paise > 0",
    )


def _recreate_enum(table: str, column: str, enum_name: str, values: tuple[str, ...], default: str):
    """PostgreSQL cannot drop an enum value, so the type is rebuilt without it."""
    quoted = ", ".join(f"'{value}'" for value in values)
    op.execute(f"ALTER TYPE {enum_name} RENAME TO {enum_name}_old")
    op.execute(f"CREATE TYPE {enum_name} AS ENUM ({quoted})")
    op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} DROP DEFAULT")
    op.execute(
        f"ALTER TABLE {table} ALTER COLUMN {column} TYPE {enum_name} "
        f"USING {column}::text::{enum_name}"
    )
    op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} SET DEFAULT '{default}'")
    op.execute(f"DROP TYPE {enum_name}_old")


def downgrade() -> None:
    op.drop_constraint("ck_applications_counter_positive", "applications", type_="check")
    op.drop_constraint("ck_applications_bid_positive", "applications", type_="check")
    op.drop_column("applications", "counter_paise")
    op.drop_column("applications", "bid_paise")

    op.execute("UPDATE applications SET status = 'REJECTED' WHERE status::text = 'WITHDRAWN'")
    _recreate_enum(
        "applications",
        "status",
        "application_status",
        ("APPLIED", "ACCEPTED", "REJECTED", "COMPLETED"),
        "APPLIED",
    )
    op.execute("UPDATE gigs SET state = 'CLOSED' WHERE state::text = 'WITHDRAWN'")
    _recreate_enum("gigs", "state", "gig_state", ("OPEN", "CLOSED"), "OPEN")
