"""Read-only aggregates for the ledger reconciliation report (FR-8.8).

Each query answers one question from first principles, from the ledger on one
side and the contracts on the other, so the report can catch a disagreement
between them rather than restating either one.
"""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.contract import Contract, ContractStatus
from app.models.gig import Gig
from app.models.ledger import (
    SETTLEMENT_REASONS,
    Account,
    AccountKind,
    LedgerEntry,
    LedgerReason,
    LedgerTransaction,
)

# Escrow is owed while a contract is live, and must be zero once it settles.
ACTIVE = (
    ContractStatus.ACCEPTED,
    ContractStatus.DELIVERED,
    ContractStatus.REVISION,
    ContractStatus.DISPUTED,
)
SETTLED = (ContractStatus.RELEASED, ContractStatus.REFUNDED, ContractStatus.SPLIT)


def _sum(db: Session, *conditions) -> int:
    query = select(func.coalesce(func.sum(LedgerEntry.amount_paise), 0)).join(
        Account, LedgerEntry.account_id == Account.id
    )
    return int(db.scalar(query.where(*conditions)) if conditions else db.scalar(query))


def ledger_total(db: Session) -> int:
    return _sum(db)


def balance_by_kind(db: Session, kind: AccountKind) -> int:
    return _sum(db, Account.kind == kind)


def total_deposited(db: Session) -> int:
    """Everything credited to students by simulated top-ups."""
    return int(
        db.scalar(
            select(func.coalesce(func.sum(LedgerEntry.amount_paise), 0))
            .join(LedgerTransaction, LedgerEntry.transaction_id == LedgerTransaction.id)
            .where(LedgerTransaction.reason == LedgerReason.DEPOSIT, LedgerEntry.amount_paise > 0)
        )
    )


def unbalanced_transactions(db: Session) -> int:
    """Transactions with fewer than two entries or a non-zero sum."""
    per_transaction = (
        select(
            LedgerTransaction.id,
            func.count(LedgerEntry.id).label("entries"),
            func.coalesce(func.sum(LedgerEntry.amount_paise), 0).label("total"),
        )
        .outerjoin(LedgerEntry, LedgerEntry.transaction_id == LedgerTransaction.id)
        .group_by(LedgerTransaction.id)
        .subquery()
    )
    return int(
        db.scalar(
            select(func.count())
            .select_from(per_transaction)
            .where(or_(per_transaction.c.entries < 2, per_transaction.c.total != 0))
        )
        or 0
    )


def overdrawn_accounts(db: Session) -> int:
    balances = (
        select(Account.id, func.coalesce(func.sum(LedgerEntry.amount_paise), 0).label("balance"))
        .outerjoin(LedgerEntry, LedgerEntry.account_id == Account.id)
        .where(Account.kind != AccountKind.PLATFORM)
        .group_by(Account.id)
        .subquery()
    )
    return int(
        db.scalar(select(func.count()).select_from(balances).where(balances.c.balance < 0)) or 0
    )


def escrow_owed(db: Session) -> int:
    return int(
        db.scalar(
            select(func.coalesce(func.sum(Contract.amount_paise), 0)).where(
                Contract.status.in_(ACTIVE)
            )
        )
    )


def contract_positions(db: Session) -> list[dict]:
    """Per contract: status, agreed amount, what the ledger still holds for it,
    and how many holds and settlements it has."""
    held = (
        select(
            LedgerTransaction.contract_id,
            func.sum(LedgerEntry.amount_paise).label("held"),
        )
        .join(LedgerEntry, LedgerEntry.transaction_id == LedgerTransaction.id)
        .join(Account, LedgerEntry.account_id == Account.id)
        .where(Account.kind == AccountKind.HELD)
        .group_by(LedgerTransaction.contract_id)
        .subquery()
    )
    holds = (
        select(LedgerTransaction.contract_id, func.count().label("holds"))
        .where(LedgerTransaction.reason == LedgerReason.ESCROW_HOLD)
        .group_by(LedgerTransaction.contract_id)
        .subquery()
    )
    settlements = (
        select(LedgerTransaction.contract_id, func.count().label("settlements"))
        .where(LedgerTransaction.reason.in_(SETTLEMENT_REASONS))
        .group_by(LedgerTransaction.contract_id)
        .subquery()
    )
    rows = db.execute(
        select(
            Contract.id,
            Contract.gig_title,
            Contract.status,
            Contract.amount_paise,
            func.coalesce(held.c.held, 0),
            func.coalesce(holds.c.holds, 0),
            func.coalesce(settlements.c.settlements, 0),
        )
        .outerjoin(held, held.c.contract_id == Contract.id)
        .outerjoin(holds, holds.c.contract_id == Contract.id)
        .outerjoin(settlements, settlements.c.contract_id == Contract.id)
        .order_by(Contract.created_at)
    ).all()
    return [
        {
            "contract_id": contract_id,
            "gig_title": title,
            "status": status,
            "amount_paise": int(amount),
            "held_paise": int(held_paise),
            "holds": int(hold_count),
            "settlements": int(settlement_count),
        }
        for contract_id, title, status, amount, held_paise, hold_count, settlement_count in rows
    ]


def held_by_owner(db: Session) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(Account.owner_id, func.coalesce(func.sum(LedgerEntry.amount_paise), 0))
        .outerjoin(LedgerEntry, LedgerEntry.account_id == Account.id)
        .where(Account.kind == AccountKind.HELD)
        .group_by(Account.owner_id)
    ).all()
    return {owner: int(total) for owner, total in rows}


def owed_by_poster(db: Session) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(Gig.poster_id, func.sum(Contract.amount_paise))
        .join(Gig, Contract.gig_id == Gig.id)
        .where(Contract.status.in_(ACTIVE))
        .group_by(Gig.poster_id)
    ).all()
    return {poster: int(total) for poster, total in rows}
