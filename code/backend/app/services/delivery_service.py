"""Delivery, review and settlement by the contract's own parties (SRS Figures 2.6, 2.8).

Transitions 2 to 5 and 7 of Figure 3.1. Nothing here commits: the router commits,
through the idempotency runner where money moves, so the status change, its
history row and its ledger effect land together or not at all.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import (
    ContractNotFound,
    DeliverableHashMismatch,
    InvalidStatusTransition,
    NotContractPoster,
    NotContractWorker,
    ObjectAlreadyExists,
    RevisionLimitReached,
    UploadNotFound,
)
from app.models.contract import Contract, ContractStatus
from app.models.user import User, UserRole
from app.repositories import contract_repo, delivery_repo
from app.services import contract_service, escrow_service, object_store
from app.services.contract_service import Trigger

UPLOADABLE = (ContractStatus.ACCEPTED, ContractStatus.REVISION)


def _now() -> datetime:
    return datetime.now(UTC)


def request_upload(
    db: Session, contract_id: uuid.UUID, worker: User
) -> tuple[str, object_store.SignedUrl]:
    """Issue a fresh object key and a short-lived signed address to upload it to."""
    contract = contract_service.get_for_user(db, contract_id, worker)
    if contract.worker_id != worker.id:
        raise NotContractWorker()
    if contract.status not in UPLOADABLE:
        raise InvalidStatusTransition(
            "Work can only be uploaded while the contract is accepted or in revision."
        )
    key = object_store.new_key(contract.id)
    return key, object_store.signed_url("PUT", key)


def submit(
    db: Session,
    contract_id: uuid.UUID,
    worker: User,
    *,
    object_key: str,
    sha256: str,
    filename: str,
    note: str | None,
) -> Contract:
    """Record an uploaded file as a deliverable: transition 2, or 4 after a revision."""
    contract = contract_service.lock_for_participant(db, contract_id, worker)
    if contract.worker_id != worker.id:
        raise NotContractWorker()
    contract_service.apply_transition(db, contract, Trigger.DELIVER, worker)

    if not object_store.belongs_to(object_key, contract.id):
        raise UploadNotFound()
    stored = object_store.stat(object_key)
    if stored is None:
        raise UploadNotFound()
    if stored.sha256 != sha256.lower():
        raise DeliverableHashMismatch()

    try:
        delivery_repo.create_deliverable(
            db,
            contract_id=contract.id,
            uploader_id=worker.id,
            object_key=object_key,
            sha256=stored.sha256,
            size_bytes=stored.size_bytes,
            filename=filename,
            note=note,
        )
    except IntegrityError as exc:  # unique object_key: one file, one deliverable
        raise ObjectAlreadyExists("That upload has already been submitted.") from exc

    contract.confirmation_deadline = _now() + timedelta(hours=settings.confirmation_window_hours)
    return contract_service.reload(db, contract)


def request_revision(db: Session, contract_id: uuid.UUID, poster: User) -> Contract:
    """Transition 3: send the work back, up to MAX_REVISIONS times. No ledger effect."""
    contract = contract_service.lock_for_participant(db, contract_id, poster)
    if contract.gig.poster_id != poster.id:
        raise NotContractPoster()
    if contract.status is ContractStatus.DELIVERED and (
        contract.revisions_used >= settings.max_revisions
    ):
        raise RevisionLimitReached(
            f"This contract has used all {settings.max_revisions} revisions. "
            "Confirm the work or raise a dispute."
        )
    contract_service.apply_transition(db, contract, Trigger.REQUEST_REVISION, poster)
    contract.revisions_used += 1
    contract.confirmation_deadline = None
    return contract_service.reload(db, contract)


def confirm(db: Session, contract_id: uuid.UUID, poster: User) -> Contract:
    """Transition 5: the poster accepts the work and the hold is paid to the worker."""
    contract = contract_service.lock_for_participant(db, contract_id, poster)
    if contract.gig.poster_id != poster.id:
        raise NotContractPoster()
    contract_service.apply_transition(db, contract, Trigger.CONFIRM, poster)
    escrow_service.release(db, contract, poster)
    contract.confirmation_deadline = None
    contract_service.mark_paid(contract)
    return contract_service.reload(db, contract)


def raise_dispute(db: Session, contract_id: uuid.UUID, user: User, reason: str) -> Contract:
    """Transition 7: either party disputes delivered work. Funds stay held."""
    contract = contract_service.lock_for_participant(db, contract_id, user)
    contract_service.apply_transition(db, contract, Trigger.RAISE_DISPUTE, user)
    delivery_repo.create_dispute(db, contract_id=contract.id, raised_by_id=user.id, reason=reason)
    contract.confirmation_deadline = None
    return contract_service.reload(db, contract)


def download_url(
    db: Session, contract_id: uuid.UUID, deliverable_id: uuid.UUID, user: User
) -> object_store.SignedUrl:
    """A short-lived download link, for the contract's parties or an administrator."""
    if user.role is UserRole.ADMIN:
        if contract_repo.get(db, contract_id) is None:
            raise ContractNotFound()
    else:
        contract_service.get_for_user(db, contract_id, user)
    deliverable = delivery_repo.get_deliverable(db, contract_id, deliverable_id)
    if deliverable is None:
        raise UploadNotFound("That deliverable does not exist.")
    return object_store.signed_url("GET", deliverable.object_key, filename=deliverable.filename)
