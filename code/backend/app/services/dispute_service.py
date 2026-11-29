"""Administrator review and resolution of disputes (SRS Figure 2.9, FR-8.4, FR-8.5).

Resolution is transitions 9, 10 and 11 of Figure 3.1. It takes the contract row
lock, writes one balanced transaction that clears the hold completely, and
records the ruling; the router commits all of it together. An administrator may
never rule on a contract they are a party to (BR-10).
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.errors import AdminIsParty, DisputeNotFound, InvalidSplit
from app.models.audit import AuditAction
from app.models.delivery import Dispute, DisputeOutcome
from app.models.user import User
from app.repositories import audit_repo, contract_repo, delivery_repo
from app.services import contract_service, escrow_service
from app.services.contract_service import Trigger
from app.services.gig_service import MAX_PAGE_SIZE

RULINGS = {
    DisputeOutcome.RELEASED: Trigger.RULE_FOR_WORKER,
    DisputeOutcome.REFUNDED: Trigger.RULE_FOR_POSTER,
    DisputeOutcome.SPLIT: Trigger.RULE_SPLIT,
}


def list_disputes(
    db: Session, *, open_only: bool | None, page: int = 1, page_size: int = 12
) -> tuple[list[Dispute], int, int]:
    page_size = min(page_size, MAX_PAGE_SIZE)
    items, total = delivery_repo.list_disputes(
        db, open_only=open_only, page=page, page_size=page_size
    )
    return items, total, max(1, -(-total // page_size))


def get(db: Session, dispute_id: uuid.UUID) -> Dispute:
    dispute = delivery_repo.get_dispute(db, dispute_id)
    if dispute is None:
        raise DisputeNotFound()
    return dispute


def resolve(
    db: Session,
    dispute_id: uuid.UUID,
    admin: User,
    *,
    outcome: DisputeOutcome,
    worker_share_paise: int | None,
    note: str,
) -> Dispute:
    dispute = get(db, dispute_id)
    contract = contract_repo.get_for_update(db, dispute.contract_id)
    if contract is None:
        raise DisputeNotFound()
    if admin.id in (contract.worker_id, contract.gig.poster_id):
        raise AdminIsParty()

    if outcome is DisputeOutcome.SPLIT:
        if worker_share_paise is None or not 0 < worker_share_paise < contract.amount_paise:
            raise InvalidSplit()
    else:
        worker_share_paise = None

    # Validates DISPUTED -> terminal under the lock, so a second ruling is a 409.
    contract_service.apply_transition(db, contract, RULINGS[outcome], admin)
    if outcome is DisputeOutcome.RELEASED:
        escrow_service.release(db, contract, admin)
    elif outcome is DisputeOutcome.REFUNDED:
        escrow_service.refund(db, contract, admin)
    else:
        escrow_service.split(db, contract, worker_share_paise, admin)
    if outcome is not DisputeOutcome.REFUNDED:
        contract_service.mark_paid(contract)

    # The contract row lock taken above already serialises rulings: a second
    # one fails the DISPUTED check, so the dispute row needs no lock of its own.
    dispute.outcome = outcome
    dispute.worker_share_paise = worker_share_paise
    dispute.resolution_note = note
    dispute.resolved_by_id = admin.id
    dispute.resolved_at = datetime.now(UTC)
    audit_repo.record(
        db,
        action=AuditAction.DISPUTE_RESOLVED,
        target_type="dispute",
        target_id=dispute.id,
        actor_id=admin.id,
        details={
            "contract_id": str(contract.id),
            "outcome": outcome.value,
            "worker_share_paise": worker_share_paise,
            "amount_paise": contract.amount_paise,
            "note": note,
        },
    )
    db.flush()
    db.expire(dispute)
    contract_service.reload(db, contract)
    return dispute
