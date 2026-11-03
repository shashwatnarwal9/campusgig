"""Add accounts, the double-entry ledger, and idempotency keys.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-03

The accounting rules live in the database, not only in the service:

* every ledger transaction sums to zero and has at least two entries, checked by
  deferred constraint triggers so a half-written transaction cannot commit;
* no student account may end a transaction below zero;
* ledger rows are append-only: UPDATE, DELETE and TRUNCATE are rejected.
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

account_kind = postgresql.ENUM(
    "AVAILABLE", "HELD", "PLATFORM", name="account_kind", create_type=False
)
ledger_reason = postgresql.ENUM(
    "DEPOSIT",
    "ESCROW_HOLD",
    "ESCROW_RELEASE",
    "ESCROW_REFUND",
    "ESCROW_SPLIT",
    name="ledger_reason",
    create_type=False,
)


def _uuid_pk() -> sa.Column:
    return sa.Column(
        "id",
        postgresql.UUID(as_uuid=True),
        server_default=sa.text("gen_random_uuid()"),
        nullable=False,
    )


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def upgrade() -> None:
    account_kind.create(op.get_bind(), checkfirst=True)
    ledger_reason.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "accounts",
        _uuid_pk(),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("kind", account_kind, nullable=False),
        _created_at(),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_id", "kind", name="uq_accounts_owner_kind"),
        sa.CheckConstraint(
            "(kind = 'PLATFORM') = (owner_id IS NULL)", name="ck_accounts_platform_unowned"
        ),
    )
    op.create_index(
        "uq_accounts_single_platform",
        "accounts",
        ["kind"],
        unique=True,
        postgresql_where=sa.text("kind = 'PLATFORM'"),
    )

    op.create_table(
        "ledger_transactions",
        _uuid_pk(),
        sa.Column("reason", ledger_reason, nullable=False),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        _created_at(),
        sa.ForeignKeyConstraint(["contract_id"], ["contracts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "(reason = 'DEPOSIT') = (contract_id IS NULL)",
            name="ck_ledger_transactions_contract_reason",
        ),
    )
    op.create_index(
        "uq_ledger_transactions_one_hold",
        "ledger_transactions",
        ["contract_id"],
        unique=True,
        postgresql_where=sa.text("reason = 'ESCROW_HOLD'"),
    )
    op.create_index(
        "uq_ledger_transactions_one_settlement",
        "ledger_transactions",
        ["contract_id"],
        unique=True,
        postgresql_where=sa.text("reason IN ('ESCROW_RELEASE', 'ESCROW_REFUND', 'ESCROW_SPLIT')"),
    )

    op.create_table(
        "ledger_entries",
        _uuid_pk(),
        sa.Column("transaction_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        _created_at(),
        sa.ForeignKeyConstraint(
            ["transaction_id"], ["ledger_transactions.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("amount_paise <> 0", name="ck_ledger_entries_nonzero"),
    )
    op.create_index(
        "ix_ledger_entries_account_created", "ledger_entries", ["account_id", "created_at"]
    )
    op.create_index("ix_ledger_entries_transaction", "ledger_entries", ["transaction_id"])

    op.create_table(
        "idempotency_keys",
        _uuid_pk(),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("request_hash", sa.Text(), nullable=False),
        sa.Column("response_body", postgresql.JSONB(), nullable=True),
        _created_at(),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "key", name="uq_idempotency_keys_user_key"),
        sa.CheckConstraint("char_length(key) BETWEEN 1 AND 255", name="ck_idempotency_keys_length"),
    )

    # --- sum-to-zero, verified at commit (FR-7.3) ----------------------------
    op.execute(
        """
        CREATE FUNCTION check_ledger_transaction_balanced() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE
            txn_id uuid;
            entry_count integer;
            entry_sum numeric;
        BEGIN
            IF TG_TABLE_NAME = 'ledger_transactions' THEN
                txn_id := NEW.id;
            ELSE
                txn_id := NEW.transaction_id;
            END IF;
            SELECT count(*), coalesce(sum(amount_paise), 0)
              INTO entry_count, entry_sum
              FROM ledger_entries WHERE transaction_id = txn_id;
            IF entry_count < 2 OR entry_sum <> 0 THEN
                RAISE EXCEPTION
                    'ledger transaction % is unbalanced (% entries, sum %)',
                    txn_id, entry_count, entry_sum
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NULL;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_ledger_entries_balanced
        AFTER INSERT ON ledger_entries
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION check_ledger_transaction_balanced()
        """
    )
    # Catches a transaction header committed with no entries at all.
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_ledger_transactions_balanced
        AFTER INSERT ON ledger_transactions
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION check_ledger_transaction_balanced()
        """
    )

    # --- no student account may be overdrawn -------------------------------
    # The service already checks under a row lock; this is the backstop.
    op.execute(
        """
        CREATE FUNCTION check_ledger_account_not_overdrawn() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE
            balance numeric;
        BEGIN
            IF (SELECT kind FROM accounts WHERE id = NEW.account_id) = 'PLATFORM' THEN
                RETURN NULL;
            END IF;
            SELECT coalesce(sum(amount_paise), 0) INTO balance
              FROM ledger_entries WHERE account_id = NEW.account_id;
            IF balance < 0 THEN
                RAISE EXCEPTION 'account % would be overdrawn (balance %)',
                    NEW.account_id, balance
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NULL;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_ledger_entries_not_overdrawn
        AFTER INSERT ON ledger_entries
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION check_ledger_account_not_overdrawn()
        """
    )

    # --- append-only (FR-7.4) -----------------------------------------------
    op.execute(
        """
        CREATE FUNCTION reject_ledger_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'the ledger is append-only'
                USING ERRCODE = 'integrity_constraint_violation';
        END;
        $$
        """
    )
    for table in ("ledger_transactions", "ledger_entries"):
        op.execute(
            f"""
            CREATE TRIGGER trg_{table}_immutable
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION reject_ledger_mutation()
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_{table}_no_truncate
            BEFORE TRUNCATE ON {table}
            FOR EACH STATEMENT EXECUTE FUNCTION reject_ledger_mutation()
            """
        )

    # --- accounts for the platform and every existing student (FR-7.7) ------
    op.execute("INSERT INTO accounts (owner_id, kind) VALUES (NULL, 'PLATFORM')")
    op.execute(
        """
        INSERT INTO accounts (owner_id, kind)
        SELECT u.id, k.kind::account_kind
          FROM users u CROSS JOIN (VALUES ('AVAILABLE'), ('HELD')) AS k(kind)
        """
    )


def downgrade() -> None:
    for table in ("ledger_entries", "ledger_transactions"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_no_truncate ON {table}")
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_immutable ON {table}")
    op.execute("DROP FUNCTION IF EXISTS reject_ledger_mutation()")
    op.execute("DROP TRIGGER IF EXISTS trg_ledger_entries_not_overdrawn ON ledger_entries")
    op.execute("DROP FUNCTION IF EXISTS check_ledger_account_not_overdrawn()")
    op.execute("DROP TRIGGER IF EXISTS trg_ledger_transactions_balanced ON ledger_transactions")
    op.execute("DROP TRIGGER IF EXISTS trg_ledger_entries_balanced ON ledger_entries")
    op.execute("DROP FUNCTION IF EXISTS check_ledger_transaction_balanced()")

    op.drop_table("idempotency_keys")
    op.drop_index("ix_ledger_entries_transaction", table_name="ledger_entries")
    op.drop_index("ix_ledger_entries_account_created", table_name="ledger_entries")
    op.drop_table("ledger_entries")
    op.drop_index("uq_ledger_transactions_one_settlement", table_name="ledger_transactions")
    op.drop_index("uq_ledger_transactions_one_hold", table_name="ledger_transactions")
    op.drop_table("ledger_transactions")
    op.drop_index("uq_accounts_single_platform", table_name="accounts")
    op.drop_table("accounts")
    ledger_reason.drop(op.get_bind(), checkfirst=True)
    account_kind.drop(op.get_bind(), checkfirst=True)
