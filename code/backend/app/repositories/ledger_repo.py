import uuid

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.contract import Contract
from app.models.ledger import Account, AccountKind, LedgerEntry, LedgerReason, LedgerTransaction


def ensure_user_accounts(db: Session, user_id: uuid.UUID) -> None:
    """Create the student's available and held accounts if they do not exist yet."""
    db.execute(
        insert(Account)
        .values(
            [
                {"owner_id": user_id, "kind": kind}
                for kind in (AccountKind.AVAILABLE, AccountKind.HELD)
            ]
        )
        .on_conflict_do_nothing(constraint="uq_accounts_owner_kind")
    )


def get_user_account(
    db: Session, user_id: uuid.UUID, kind: AccountKind, *, lock: bool = False
) -> Account:
    ensure_user_accounts(db, user_id)
    query = select(Account).where(Account.owner_id == user_id, Account.kind == kind)
    if lock:
        query = query.with_for_update(of=Account)
    return db.scalars(query).one()


def describe_accounts(db: Session, account_ids: list[uuid.UUID]) -> dict[uuid.UUID, Account]:
    return {
        account.id: account
        for account in db.scalars(select(Account).where(Account.id.in_(account_ids))).all()
    }


def find_user_account(db: Session, user_id: uuid.UUID, kind: AccountKind) -> Account | None:
    """Read-only lookup, for GET requests that must not write."""
    return db.scalar(select(Account).where(Account.owner_id == user_id, Account.kind == kind))


def get_platform_account(db: Session) -> Account:
    db.execute(
        insert(Account)
        .values(owner_id=None, kind=AccountKind.PLATFORM)
        .on_conflict_do_nothing(
            # A literal, not a bound parameter: PostgreSQL can only match a
            # partial unique index when the predicate is spelled out in SQL.
            index_elements=["kind"],
            index_where=text("kind = 'PLATFORM'"),
        )
    )
    return db.scalars(select(Account).where(Account.kind == AccountKind.PLATFORM)).one()


def balance(db: Session, account_id: uuid.UUID) -> int:
    return int(
        db.scalar(
            select(func.coalesce(func.sum(LedgerEntry.amount_paise), 0)).where(
                LedgerEntry.account_id == account_id
            )
        )
    )


def create_transaction(
    db: Session,
    *,
    reason: LedgerReason,
    entries: list[tuple[uuid.UUID, int]],
    contract_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    external_ref: str | None = None,
) -> LedgerTransaction:
    transaction = LedgerTransaction(
        reason=reason, contract_id=contract_id, actor_id=actor_id, external_ref=external_ref
    )
    db.add(transaction)
    db.flush()
    for account_id, amount_paise in entries:
        db.add(
            LedgerEntry(
                transaction_id=transaction.id, account_id=account_id, amount_paise=amount_paise
            )
        )
    db.flush()
    return transaction


def contract_transactions(db: Session, contract_id: uuid.UUID) -> list[LedgerTransaction]:
    return list(
        db.scalars(
            select(LedgerTransaction)
            .where(LedgerTransaction.contract_id == contract_id)
            .order_by(LedgerTransaction.created_at, LedgerTransaction.id)
        )
        .unique()
        .all()
    )


def held_for_contract(db: Session, contract_id: uuid.UUID) -> int:
    """What is still in escrow for one contract: the net of its entries on held accounts."""
    return int(
        db.scalar(
            select(func.coalesce(func.sum(LedgerEntry.amount_paise), 0))
            .join(LedgerTransaction, LedgerEntry.transaction_id == LedgerTransaction.id)
            .join(Account, LedgerEntry.account_id == Account.id)
            .where(LedgerTransaction.contract_id == contract_id, Account.kind == AccountKind.HELD)
        )
    )


def list_entries_for_owner(
    db: Session, owner_id: uuid.UUID, *, page: int, page_size: int
) -> tuple[list[LedgerEntry], int]:
    conditions = (Account.owner_id == owner_id,)
    total = (
        db.scalar(
            select(func.count())
            .select_from(LedgerEntry)
            .join(Account, LedgerEntry.account_id == Account.id)
            .where(*conditions)
        )
        or 0
    )
    rows = (
        db.scalars(
            select(LedgerEntry)
            .join(Account, LedgerEntry.account_id == Account.id)
            .where(*conditions)
            .order_by(LedgerEntry.created_at.desc(), LedgerEntry.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return list(rows), total


def paid_out_to(db: Session, user_id: uuid.UUID) -> int:
    """Paise escrow has paid into the user's available account as a worker."""
    return int(
        db.scalar(
            select(func.coalesce(func.sum(LedgerEntry.amount_paise), 0))
            .join(LedgerTransaction, LedgerEntry.transaction_id == LedgerTransaction.id)
            .join(Account, LedgerEntry.account_id == Account.id)
            .join(Contract, LedgerTransaction.contract_id == Contract.id)
            .where(
                Account.owner_id == user_id,
                Account.kind == AccountKind.AVAILABLE,
                Contract.worker_id == user_id,
                LedgerTransaction.reason.in_(
                    (LedgerReason.ESCROW_RELEASE, LedgerReason.ESCROW_SPLIT)
                ),
            )
        )
    )
