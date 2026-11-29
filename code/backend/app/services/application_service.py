"""Applying to gigs and moving applications through their statuses."""

import uuid
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import (
    AlreadyApplied,
    ApplicationNotFound,
    CannotApplyToOwnGig,
    ContractAlreadyExists,
    GigNotFound,
    GigNotOpen,
    InvalidStatusTransition,
    NoCounterOffer,
    NotApplicant,
    NotGigOwner,
)
from app.models.application import Application, ApplicationStatus
from app.models.gig import GigState
from app.models.user import User
from app.repositories import application_repo, contract_repo, gig_repo, ledger_repo
from app.services import contract_service
from app.services.gig_service import MAX_PAGE_SIZE

# Only the gig owner drives these, and only forwards. ACCEPTED -> COMPLETED is not
# a poster action any more: the contract completes the application when it pays
# the worker (contract_service.mark_paid).
ALLOWED_TRANSITIONS: dict[ApplicationStatus, set[ApplicationStatus]] = {
    ApplicationStatus.APPLIED: {ApplicationStatus.ACCEPTED, ApplicationStatus.REJECTED},
    ApplicationStatus.ACCEPTED: set(),
    ApplicationStatus.REJECTED: set(),
    ApplicationStatus.COMPLETED: set(),
    # Only the applicant can withdraw (`withdraw`), never the poster.
    ApplicationStatus.WITHDRAWN: set(),
}


def apply_to_gig(
    db: Session,
    gig_id: uuid.UUID,
    applicant: User,
    message: str | None,
    bid_paise: int | None = None,
) -> Application:
    gig = gig_repo.get(db, gig_id)
    if gig is None:
        raise GigNotFound()
    if gig.poster_id == applicant.id:
        raise CannotApplyToOwnGig()
    if gig.state is not GigState.OPEN:
        raise GigNotOpen()

    try:
        application = application_repo.create(
            db, gig_id=gig.id, applicant_id=applicant.id, message=message, bid_paise=bid_paise
        )
        db.commit()
    except IntegrityError as exc:  # unique(gig_id, applicant_id)
        db.rollback()
        raise AlreadyApplied() from exc

    return application


def list_mine(
    db: Session,
    applicant: User,
    *,
    status: ApplicationStatus | None = None,
    page: int = 1,
    page_size: int = 12,
) -> tuple[list[Application], int, int]:
    page_size = min(page_size, MAX_PAGE_SIZE)
    items, total = application_repo.list_for_applicant(
        db, applicant.id, status=status, page=page, page_size=page_size
    )
    return items, total, max(1, -(-total // page_size))


def my_summary(db: Session, applicant: User) -> dict[str, Decimal | int]:
    counts = application_repo.count_by_status(db, applicant.id)
    return {
        "total": sum(counts.values()),
        "applied": counts.get(ApplicationStatus.APPLIED, 0),
        "accepted": counts.get(ApplicationStatus.ACCEPTED, 0),
        "rejected": counts.get(ApplicationStatus.REJECTED, 0),
        "completed": counts.get(ApplicationStatus.COMPLETED, 0),
        "withdrawn": counts.get(ApplicationStatus.WITHDRAWN, 0),
        # What escrow has actually paid this student, from the ledger.
        "earned": Decimal(ledger_repo.paid_out_to(db, applicant.id)) / 100,
        # The agreed amount of their contracts that have not settled yet.
        "in_progress_value": Decimal(contract_repo.unsettled_amount_for_worker(db, applicant.id))
        / 100,
    }


def list_for_my_gig(db: Session, gig_id: uuid.UUID, owner: User) -> list[Application]:
    gig = gig_repo.get(db, gig_id)
    if gig is None:
        raise GigNotFound()
    if gig.poster_id != owner.id:
        raise NotGigOwner()
    return application_repo.list_for_gig(db, gig.id)


def set_status(
    db: Session, application_id: uuid.UUID, owner: User, new_status: ApplicationStatus
) -> Application:
    try:
        application = decide(db, application_id, owner, new_status)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return application


def decide(
    db: Session, application_id: uuid.UUID, owner: User, new_status: ApplicationStatus
) -> Application:
    """Apply the poster's decision without committing, so the caller can commit
    it together with an idempotency record. On error the caller must roll back."""
    application = application_repo.get(db, application_id)
    if application is None:
        raise ApplicationNotFound()

    # Serialize every decision for a gig. Refresh the application after taking
    # the lock because another request may have changed it while we waited.
    gig = gig_repo.get_for_update(db, application.gig_id)
    if gig is None:
        raise GigNotFound()
    db.refresh(application)

    if application.gig.poster_id != owner.id:
        raise NotGigOwner()

    if new_status not in ALLOWED_TRANSITIONS[application.status]:
        raise InvalidStatusTransition(
            f"An application cannot go from {application.status} to {new_status}."
        )

    try:
        application.status = new_status

        if new_status is ApplicationStatus.ACCEPTED:
            # Contract terms, status history and the escrow hold share this
            # transaction with the winner, gig closure, and rejection of every
            # competing applicant.
            contract_service.create_for_award(db, application.gig, application, owner)
            application.gig.state = GigState.CLOSED
            application_repo.reject_other_pending(db, application.gig_id, application.id)
        db.flush()
    except IntegrityError as exc:
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint in {"uq_contracts_gig_id", "uq_contracts_application_id"}:
            raise ContractAlreadyExists() from exc
        raise
    return application


def _lock_pending(db: Session, application_id: uuid.UUID) -> Application:
    """Lock the application's gig, the same lock an award takes, then re-read
    the application so a decision made while we waited is seen."""
    application = application_repo.get(db, application_id)
    if application is None:
        raise ApplicationNotFound()
    if gig_repo.get_for_update(db, application.gig_id) is None:
        raise GigNotFound()
    db.refresh(application)
    return application


def _commit(db: Session, action) -> Application:
    try:
        application = action()
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(application)
    return application


def withdraw(db: Session, application_id: uuid.UUID, applicant: User) -> Application:
    """FR-4.8: the applicant pulls an application that has not been accepted."""

    def action() -> Application:
        application = _lock_pending(db, application_id)
        if application.applicant_id != applicant.id:
            raise NotApplicant()
        if application.status is not ApplicationStatus.APPLIED:
            raise InvalidStatusTransition(
                f"An application that is {application.status.lower()} cannot be withdrawn."
            )
        application.status = ApplicationStatus.WITHDRAWN
        application.counter_paise = None
        return application

    return _commit(db, action)


def counter_offer(
    db: Session, application_id: uuid.UUID, poster: User, amount_paise: int
) -> Application:
    """FR-4.9: the poster proposes a different price. It binds only once the
    applicant accepts it; until then an award pays the applicant's own price."""

    def action() -> Application:
        application = _lock_pending(db, application_id)
        if application.gig.poster_id != poster.id:
            raise NotGigOwner()
        if application.status is not ApplicationStatus.APPLIED:
            raise InvalidStatusTransition(
                "Counter-offers are only possible on a pending application."
            )
        if application.gig.state is not GigState.OPEN:
            raise GigNotOpen()
        application.counter_paise = amount_paise
        return application

    return _commit(db, action)


def accept_counter(db: Session, application_id: uuid.UUID, applicant: User) -> Application:
    """FR-4.9: the applicant agrees to the poster's price, which becomes their bid."""

    def action() -> Application:
        application = _lock_pending(db, application_id)
        if application.applicant_id != applicant.id:
            raise NotApplicant()
        if application.status is not ApplicationStatus.APPLIED:
            raise InvalidStatusTransition("This application is no longer pending.")
        if application.counter_paise is None:
            raise NoCounterOffer()
        application.bid_paise = application.counter_paise
        application.counter_paise = None
        return application

    return _commit(db, action)
