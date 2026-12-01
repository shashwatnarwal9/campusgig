"""Double-entry ledger, escrow accounts and idempotency records (SRS F7).

A balance is never stored. It is the sum of the entries posted to an account,
and entries are append-only, so a correction is a new compensating transaction.
The database enforces the accounting rules at commit (see migration 0005).
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.contract import Contract


class AccountKind(enum.StrEnum):
    AVAILABLE = "AVAILABLE"
    HELD = "HELD"
    # The counterparty for value entering or leaving the system. Its balance is
    # the negative of everything students hold, so it is the one account that
    # may go below zero.
    PLATFORM = "PLATFORM"


class LedgerReason(enum.StrEnum):
    DEPOSIT = "DEPOSIT"
    ESCROW_HOLD = "ESCROW_HOLD"
    ESCROW_RELEASE = "ESCROW_RELEASE"
    ESCROW_REFUND = "ESCROW_REFUND"
    ESCROW_SPLIT = "ESCROW_SPLIT"


SETTLEMENT_REASONS = (
    LedgerReason.ESCROW_RELEASE,
    LedgerReason.ESCROW_REFUND,
    LedgerReason.ESCROW_SPLIT,
)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    kind: Mapped[AccountKind] = mapped_column(
        Enum(AccountKind, name="account_kind"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("owner_id", "kind", name="uq_accounts_owner_kind"),
        CheckConstraint(
            "(kind = 'PLATFORM') = (owner_id IS NULL)", name="ck_accounts_platform_unowned"
        ),
        Index(
            "uq_accounts_single_platform",
            "kind",
            unique=True,
            postgresql_where=text("kind = 'PLATFORM'"),
        ),
    )


class LedgerTransaction(Base):
    __tablename__ = "ledger_transactions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    reason: Mapped[LedgerReason] = mapped_column(
        Enum(LedgerReason, name="ledger_reason"), nullable=False
    )
    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contracts.id", ondelete="RESTRICT"), nullable=True
    )
    # Null for actions with no human behind them, such as a future timeout sweeper.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    # The payment gateway's order id, for a real top-up. Unique: credited once.
    external_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    contract: Mapped[Contract | None] = relationship(Contract, lazy="joined")
    entries: Mapped[list[LedgerEntry]] = relationship(back_populates="transaction")

    __table_args__ = (
        CheckConstraint(
            "(reason = 'DEPOSIT') = (contract_id IS NULL)",
            name="ck_ledger_transactions_contract_reason",
        ),
        # Transition 1 is the only edge that creates a hold, and it fires once.
        Index(
            "uq_ledger_transactions_one_hold",
            "contract_id",
            unique=True,
            postgresql_where=text("reason = 'ESCROW_HOLD'"),
        ),
        # Release, refund and split each clear the whole hold, so at most one
        # settlement can exist per contract: funds cannot be paid out twice.
        Index(
            "uq_ledger_transactions_one_settlement",
            "contract_id",
            unique=True,
            postgresql_where=text("reason IN ('ESCROW_RELEASE', 'ESCROW_REFUND', 'ESCROW_SPLIT')"),
        ),
        Index(
            "uq_ledger_transactions_external_ref",
            "external_ref",
            unique=True,
            postgresql_where=text("external_ref IS NOT NULL"),
        ),
    )


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ledger_transactions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False
    )
    # Negative is a debit, positive a credit. Whole paise, never a float.
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    transaction: Mapped[LedgerTransaction] = relationship(back_populates="entries", lazy="joined")
    account: Mapped[Account] = relationship(Account, lazy="joined")

    __table_args__ = (
        CheckConstraint("amount_paise <> 0", name="ck_ledger_entries_nonzero"),
        Index("ix_ledger_entries_account_created", "account_id", "created_at"),
        Index("ix_ledger_entries_transaction", "transaction_id"),
    )


class IdempotencyKey(Base):
    """The stored answer to a money-moving request, replayed when the key repeats."""

    __tablename__ = "idempotency_keys"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    # Keys are scoped per user, so one student can never replay another's answer.
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(Text, nullable=False)
    endpoint: Mapped[str] = mapped_column(Text, nullable=False)
    request_hash: Mapped[str] = mapped_column(Text, nullable=False)
    # Null only while the claiming transaction is still in flight; it is set
    # before that transaction commits, so a committed row always has a response.
    response_body: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("user_id", "key", name="uq_idempotency_keys_user_key"),
        CheckConstraint("char_length(key) BETWEEN 1 AND 255", name="ck_idempotency_keys_length"),
    )
