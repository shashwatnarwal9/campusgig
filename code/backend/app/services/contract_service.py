"""Contract creation, the Figure 3.1 state machine, and participant reads.

Every lifecycle edge goes through `apply_transition`, which admits only the
(state, trigger) pairs drawn in SRS Figure 3.1 and rejects everything else with
a conflict. Callers lock the contract row first (`lock_for_participant` or
`contract_repo.get_for_update`), so two concurrent requests cannot both pass
the state check. The award creates the contract, its first audit event and the
escrow hold in one transaction.
"""

import enum
import uuid

from sqlalchemy.orm import Session

from app.core.errors import ContractAlreadyExists, ContractNotFound, InvalidStatusTransition
from app.models.application import Application, ApplicationStatus
from app.models.contract import Contract, ContractStatus
from app.models.gig import Gig, GigState
from app.models.user import User
from app.repositories import contract_repo
from app.services import escrow_service
from app.services.gig_service import MAX_PAGE_SIZE


class Trigger(enum.StrEnum):
    AWARD = "award"  # 1
    DELIVER = "deliver"  # 2 and 4
    REQUEST_REVISION = "request a revision"  # 3
    CONFIRM = "confirm"  # 5
    CONFIRMATION_TIMEOUT = "release on timeout"  # 6
    RAISE_DISPUTE = "raise a dispute"  # 7
    DEADLINE_BREACH = "dispute a missed deadline"  # 8
    RULE_FOR_WORKER = "rule for the worker"  # 9
    RULE_FOR_POSTER = "rule for the poster"  # 10
    RULE_SPLIT = "split"  # 11


S = ContractStatus
TRANSITIONS: dict[tuple[ContractStatus, Trigger], ContractStatus] = {
    (S.OPEN, Trigger.AWARD): S.ACCEPTED,
    (S.ACCEPTED, Trigger.DELIVER): S.DELIVERED,
    (S.DELIVERED, Trigger.REQUEST_REVISION): S.REVISION,
    (S.REVISION, Trigger.DELIVER): S.DELIVERED,
    (S.DELIVERED, Trigger.CONFIRM): S.RELEASED,
    (S.DELIVERED, Trigger.CONFIRMATION_TIMEOUT): S.RELEASED,
    (S.DELIVERED, Trigger.RAISE_DISPUTE): S.DISPUTED,
    (S.ACCEPTED, Trigger.DEADLINE_BREACH): S.DISPUTED,
    (S.DISPUTED, Trigger.RULE_FOR_WORKER): S.RELEASED,
    (S.DISPUTED, Trigger.RULE_FOR_POSTER): S.REFUNDED,
    (S.DISPUTED, Trigger.RULE_SPLIT): S.SPLIT,
}


def apply_transition(
    db: Session, contract: Contract, trigger: Trigger, actor: User | None
) -> ContractStatus:
    """Move a locked contract along one Figure 3.1 edge and record it.

    Returns the previous status. Any pair not in the diagram is a 409.
    """
    target = TRANSITIONS.get((contract.status, trigger))
    if target is None:
        raise InvalidStatusTransition(
            f"A contract that is {contract.status.lower()} cannot {trigger.value}."
        )
    previous = contract.status
    contract.status = target
    contract_repo.create_history(
        db,
        contract_id=contract.id,
        previous_status=previous,
        new_status=target,
        actor_id=actor.id if actor else None,
    )
    return previous


def create_for_award(db: Session, gig: Gig, application: Application, poster: User) -> Contract:
    """Create the frozen agreement and record Figure 3.1 transition 1.

    The caller owns the transaction and commits it together with the accepted
    application, closed gig, and rejected competing applications.
    """
    if (
        gig.poster_id != poster.id
        or application.gig_id != gig.id
        or application.applicant_id == poster.id
        or application.status is not ApplicationStatus.ACCEPTED
        or gig.state is not GigState.OPEN
    ):
        raise InvalidStatusTransition("Only the selected applicant on an open gig can be awarded.")
    if contract_repo.get_for_gig(db, gig.id) is not None:
        raise ContractAlreadyExists()

    contract = Contract(
        gig_id=gig.id,
        application_id=application.id,
        worker_id=application.applicant_id,
        gig_title=gig.title,
        gig_description=gig.description,
        gig_category=gig.category,
        # The applicant's agreed price: their bid, or the posted budget (FR-4.9).
        amount_paise=application.offer_paise,
        deadline=gig.deadline,
        duration_days=gig.duration_days,
        status=ContractStatus.OPEN,
    )
    db.add(contract)
    db.flush()

    # Even the award edge takes and refreshes the contract row lock before
    # reading status, like every other lifecycle edge.
    locked = contract_repo.get_for_update(db, contract.id)
    if locked is None:
        raise InvalidStatusTransition("The contract is no longer open for award.")
    apply_transition(db, locked, Trigger.AWARD, poster)
    # Transition 1's ledger effect, under the same contract lock: the poster's
    # funds move into escrow, or the whole award rolls back.
    escrow_service.hold(db, locked, poster)
    return locked


def lock_for_participant(db: Session, contract_id: uuid.UUID, user: User) -> Contract:
    """Lock the contract row, then confirm the user is its poster or worker.

    A stranger gets a 404 rather than a 403, so contract ids are not probeable.
    """
    contract = contract_repo.get_for_update(db, contract_id)
    if contract is None or user.id not in (contract.worker_id, contract.gig.poster_id):
        raise ContractNotFound()
    return contract


def mark_paid(contract: Contract) -> None:
    """A payout to the worker (release or split) completes the application."""
    contract.application.status = ApplicationStatus.COMPLETED


def reload(db: Session, contract: Contract) -> Contract:
    """Write pending changes and drop cached state, so new history rows,
    deliverables and the dispute appear on the returned contract."""
    db.flush()
    db.expire(contract)
    return contract


def list_for_user(
    db: Session, participant: User, *, page: int = 1, page_size: int = 12
) -> tuple[list[Contract], int, int]:
    page_size = min(page_size, MAX_PAGE_SIZE)
    items, total = contract_repo.list_for_participant(
        db, participant, page=page, page_size=page_size
    )
    return items, total, max(1, -(-total // page_size))


def get_for_user(db: Session, contract_id: uuid.UUID, participant: User) -> Contract:
    contract = contract_repo.get_for_participant(db, contract_id, participant)
    if contract is None:
        raise ContractNotFound()
    return contract
