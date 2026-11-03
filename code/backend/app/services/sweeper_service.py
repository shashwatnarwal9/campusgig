"""The timeout sweeper: Figure 3.1 transitions 6 and 8, fired by the clock.

Each contract is handled in its own transaction under its row lock, and its
state is re-read after the lock is taken. If the poster's confirmation got the
lock first, the sweeper finds the contract already released and does nothing,
so exactly one settlement occurs (FR-6.6, SRS Figure 2.8).
"""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.contract import ContractStatus
from app.repositories import contract_repo, delivery_repo
from app.services import contract_service, escrow_service
from app.services.contract_service import Trigger

log = logging.getLogger(__name__)

MISSED_DEADLINE_REASON = "The delivery deadline passed without a deliverable being submitted."


def _release_if_expired(db: Session, contract_id: uuid.UUID, now: datetime) -> bool:
    contract = contract_repo.get_for_update(db, contract_id)
    if (
        contract is None
        or contract.status is not ContractStatus.DELIVERED
        or contract.confirmation_deadline is None
        or contract.confirmation_deadline > now
    ):
        return False
    contract_service.apply_transition(db, contract, Trigger.CONFIRMATION_TIMEOUT, None)
    escrow_service.release(db, contract, None)
    contract.confirmation_deadline = None
    contract_service.mark_paid(contract)
    return True


def _dispute_if_overdue(db: Session, contract_id: uuid.UUID, now: datetime) -> bool:
    contract = contract_repo.get_for_update(db, contract_id)
    if (
        contract is None
        or contract.status is not ContractStatus.ACCEPTED
        or contract.deadline > now
    ):
        return False
    contract_service.apply_transition(db, contract, Trigger.DEADLINE_BREACH, None)
    delivery_repo.create_dispute(
        db, contract_id=contract.id, raised_by_id=None, reason=MISSED_DEADLINE_REASON
    )
    return True


def _each(
    db: Session,
    ids: list[uuid.UUID],
    step: Callable[[Session, uuid.UUID, datetime], bool],
    now: datetime,
) -> int:
    done = 0
    for contract_id in ids:
        try:
            if step(db, contract_id, now):
                db.commit()
                done += 1
            else:
                db.rollback()
        except Exception:
            # One bad contract must not stop the rest; it is retried next sweep.
            db.rollback()
            log.exception("sweeper failed on contract %s", contract_id)
    return done


def sweep(db: Session, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC)
    released = _each(db, contract_repo.ids_due_for_release(db, now), _release_if_expired, now)
    disputed = _each(db, contract_repo.ids_past_deadline(db, now), _dispute_if_overdue, now)
    return {"released": released, "disputed": disputed}
