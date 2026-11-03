"""Escrow: the ledger effect of each contract transition in SRS Figure 3.1.

Every function here expects the caller to hold the contract row lock
(`contract_repo.get_for_update`) and to have validated the status transition,
and to commit the ledger effect in the same transaction as that transition.

Milestone 5 wires only the hold (transition 1, the award). Release, refund and
split are the settlement edges that Milestone 6 connects to delivery,
confirmation, timeouts and dispute rulings; each moves the entire held amount
out, so funds can be neither stranded nor paid out twice.
"""

from sqlalchemy.orm import Session

from app.core.errors import EscrowConflict, InsufficientFunds
from app.models.contract import Contract
from app.models.ledger import AccountKind, LedgerReason, LedgerTransaction
from app.models.user import User
from app.repositories import ledger_repo
from app.services import ledger_service


def hold(db: Session, contract: Contract, actor: User) -> LedgerTransaction:
    """Move the agreed amount from the poster's available account to their held account."""
    poster_id = contract.gig.poster_id
    if ledger_repo.contract_transactions(db, contract.id):
        raise EscrowConflict("This contract already has funds in escrow.")

    # Locking the available account serializes every debit against it, so two
    # awards by the same poster cannot both spend the same balance.
    available = ledger_repo.get_user_account(db, poster_id, AccountKind.AVAILABLE, lock=True)
    held = ledger_repo.get_user_account(db, poster_id, AccountKind.HELD)
    if ledger_repo.balance(db, available.id) < contract.amount_paise:
        raise InsufficientFunds()

    return ledger_service.post(
        db,
        reason=LedgerReason.ESCROW_HOLD,
        entries=[(available.id, -contract.amount_paise), (held.id, contract.amount_paise)],
        contract_id=contract.id,
        actor_id=actor.id,
    )


def held_amount(db: Session, contract: Contract) -> int:
    return ledger_repo.held_for_contract(db, contract.id)


def release(db: Session, contract: Contract, actor: User | None) -> LedgerTransaction:
    """Pay the whole held amount to the worker."""
    return split(db, contract, contract.amount_paise, actor)


def refund(db: Session, contract: Contract, actor: User | None) -> LedgerTransaction:
    """Return the whole held amount to the poster."""
    return split(db, contract, 0, actor)


def split(
    db: Session, contract: Contract, worker_paise: int, actor: User | None
) -> LedgerTransaction:
    """Clear the hold, paying `worker_paise` to the worker and the rest back to the poster."""
    amount = contract.amount_paise
    if type(worker_paise) is not int or not 0 <= worker_paise <= amount:
        raise ValueError("The worker's share must be whole paise within the held amount.")
    if held_amount(db, contract) != amount:
        raise EscrowConflict("There is no full hold to settle on this contract.")

    poster_id = contract.gig.poster_id
    held = ledger_repo.get_user_account(db, poster_id, AccountKind.HELD, lock=True)
    entries = [(held.id, -amount)]
    if worker_paise:
        worker = ledger_repo.get_user_account(db, contract.worker_id, AccountKind.AVAILABLE)
        entries.append((worker.id, worker_paise))
    if amount - worker_paise:
        poster = ledger_repo.get_user_account(db, poster_id, AccountKind.AVAILABLE)
        entries.append((poster.id, amount - worker_paise))

    if worker_paise == amount:
        reason = LedgerReason.ESCROW_RELEASE
    elif worker_paise == 0:
        reason = LedgerReason.ESCROW_REFUND
    else:
        reason = LedgerReason.ESCROW_SPLIT
    return ledger_service.post(
        db,
        reason=reason,
        entries=entries,
        contract_id=contract.id,
        actor_id=actor.id if actor else None,
    )
