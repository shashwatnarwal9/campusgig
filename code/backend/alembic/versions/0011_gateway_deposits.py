"""Real top-ups through a payment gateway (Razorpay).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-01

A gateway deposit carries the gateway's order id. The unique index means one
paid order can be credited once, however many times the browser callback and
the webhook report it.
"""

import sqlalchemy as sa

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ledger_transactions", sa.Column("external_ref", sa.Text(), nullable=True))
    op.create_index(
        "uq_ledger_transactions_external_ref",
        "ledger_transactions",
        ["external_ref"],
        unique=True,
        postgresql_where=sa.text("external_ref IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_ledger_transactions_external_ref", table_name="ledger_transactions")
    op.drop_column("ledger_transactions", "external_ref")
