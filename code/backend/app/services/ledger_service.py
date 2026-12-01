"""Posting balanced ledger transactions and reading balances (SRS F7).

`post` is the single place the accounting rule is enforced in application code;
the database checks it again at commit. Nothing here commits: the caller commits
the ledger effect together with the operational change that caused it.

A deposit is value entering from the platform account: either a real payment
confirmed by the gateway (see payment_service) or, with no gateway configured,
a simulated top-up.
"""

import uuid

from sqlalchemy.orm import Session

from app.models.audit import AuditAction
from app.models.ledger import AccountKind, LedgerEntry, LedgerReason, LedgerTransaction
from app.models.user import User
from app.repositories import audit_repo, ledger_repo
from app.services.gig_service import MAX_PAGE_SIZE


def post(
    db: Session,
    *,
    reason: LedgerReason,
    entries: list[tuple[uuid.UUID, int]],
    contract_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    external_ref: str | None = None,
) -> LedgerTransaction:
    if len(entries) < 2:
        raise ValueError("A ledger transaction needs at least two entries.")
    if any(type(amount) is not int or amount == 0 for _, amount in entries):
        raise ValueError("Ledger amounts must be non-zero whole paise.")
    if sum(amount for _, amount in entries) != 0:
        raise ValueError("A ledger transaction must sum to zero.")
    transaction = ledger_repo.create_transaction(
        db,
        reason=reason,
        entries=entries,
        contract_id=contract_id,
        actor_id=actor_id,
        external_ref=external_ref,
    )
    _audit(db, transaction, entries)
    return transaction


def _audit(
    db: Session, transaction: LedgerTransaction, entries: list[tuple[uuid.UUID, int]]
) -> None:
    """Every money movement passes through `post`, so this is the one place
    that writes its audit entry (NFR-20), in the same transaction."""
    accounts = ledger_repo.describe_accounts(db, [account_id for account_id, _ in entries])
    audit_repo.record(
        db,
        action=AuditAction(f"LEDGER_{transaction.reason.value}"),
        target_type="ledger_transaction",
        target_id=transaction.id,
        actor_id=transaction.actor_id,
        details={
            "reason": transaction.reason.value,
            "contract_id": str(transaction.contract_id) if transaction.contract_id else None,
            "amount_paise": sum(amount for _, amount in entries if amount > 0),
            "entries": [
                {
                    "account_id": str(account_id),
                    "kind": accounts[account_id].kind.value,
                    "owner_id": (
                        str(accounts[account_id].owner_id)
                        if accounts[account_id].owner_id
                        else None
                    ),
                    "amount_paise": amount,
                }
                for account_id, amount in entries
            ],
        },
    )


def open_accounts(db: Session, user: User) -> None:
    ledger_repo.ensure_user_accounts(db, user.id)


def deposit(
    db: Session, user: User, amount_paise: int, external_ref: str | None = None
) -> LedgerTransaction:
    """Top-up: the platform account funds the student's available account.
    `external_ref` is the gateway order id for a real payment."""
    platform = ledger_repo.get_platform_account(db)
    available = ledger_repo.get_user_account(db, user.id, AccountKind.AVAILABLE)
    return post(
        db,
        reason=LedgerReason.DEPOSIT,
        entries=[(platform.id, -amount_paise), (available.id, amount_paise)],
        actor_id=user.id,
        external_ref=external_ref,
    )


def balances(db: Session, user: User) -> dict[str, int]:
    """Read-only: an account that does not exist yet simply has a zero balance."""
    result = {}
    for field, kind in (
        ("available_paise", AccountKind.AVAILABLE),
        ("held_paise", AccountKind.HELD),
    ):
        account = ledger_repo.find_user_account(db, user.id, kind)
        result[field] = ledger_repo.balance(db, account.id) if account else 0
    return result


def statement(
    db: Session, user: User, *, page: int = 1, page_size: int = 20
) -> tuple[list[LedgerEntry], int, int]:
    page_size = min(page_size, MAX_PAGE_SIZE)
    items, total = ledger_repo.list_entries_for_owner(db, user.id, page=page, page_size=page_size)
    return items, total, max(1, -(-total // page_size))
