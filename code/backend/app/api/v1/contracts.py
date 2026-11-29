import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession, IdempotencyKey
from app.core.config import settings
from app.models.contract import Contract
from app.models.user import User
from app.schemas.common import Page
from app.schemas.contract import (
    ContractDetail,
    ContractSummary,
    DeliverableSubmit,
    DisputeCreate,
    SignedLink,
    UploadTicket,
)
from app.schemas.rating import RatingCreate
from app.services import (
    contract_service,
    delivery_service,
    escrow_service,
    idempotency_service,
    rating_service,
)
from app.services.gig_service import MAX_PAGE_SIZE

router = APIRouter(prefix="/contracts", tags=["contracts"])


def contract_detail(db: DbSession, contract: Contract) -> ContractDetail:
    detail = ContractDetail.model_validate(contract)
    detail.max_revisions = settings.max_revisions
    detail.escrow_held_paise = escrow_service.held_amount(db, contract)
    return detail


def _act(
    db: DbSession,
    user: User,
    key: str | None,
    endpoint: str,
    payload: dict,
    action: Callable[[], Contract],
) -> dict:
    """Run one lifecycle action and commit it, replaying a repeated key."""
    return idempotency_service.run(
        db,
        user=user,
        key=key,
        endpoint=endpoint,
        payload=payload,
        operation=lambda: contract_detail(db, action()).model_dump(mode="json"),
    )


@router.get("", response_model=Page[ContractSummary])
def my_contracts(
    db: DbSession,
    current_user: CurrentUser,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 12,
):
    items, total, total_pages = contract_service.list_for_user(
        db, current_user, page=page, page_size=page_size
    )
    return Page[ContractSummary](
        items=[ContractSummary.model_validate(contract) for contract in items],
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
    )


@router.get("/{contract_id}", response_model=ContractDetail)
def get_contract(contract_id: uuid.UUID, db: DbSession, current_user: CurrentUser):
    contract = contract_service.get_for_user(db, contract_id, current_user)
    return contract_detail(db, contract)


@router.post("/{contract_id}/deliverables/upload-url", response_model=UploadTicket)
def upload_url(contract_id: uuid.UUID, db: DbSession, current_user: CurrentUser):
    """Worker only. A short-lived address to PUT the file to, before submitting it."""
    key, link = delivery_service.request_upload(db, contract_id, current_user)
    return UploadTicket(
        url=link.url,
        expires_at=link.expires_at,
        object_key=key,
        max_bytes=settings.max_deliverable_bytes,
    )


@router.post(
    "/{contract_id}/deliverables",
    response_model=ContractDetail,
    status_code=status.HTTP_201_CREATED,
)
def submit_deliverable(
    contract_id: uuid.UUID,
    payload: DeliverableSubmit,
    db: DbSession,
    current_user: CurrentUser,
    idempotency_key: IdempotencyKey = None,
):
    """Worker only. Records the uploaded file and its hash; starts the confirmation window."""
    return _act(
        db,
        current_user,
        idempotency_key,
        f"POST /contracts/{contract_id}/deliverables",
        payload.model_dump(mode="json"),
        lambda: delivery_service.submit(db, contract_id, current_user, **payload.model_dump()),
    )


@router.get("/{contract_id}/deliverables/{deliverable_id}/download-url", response_model=SignedLink)
def download_url(
    contract_id: uuid.UUID, deliverable_id: uuid.UUID, db: DbSession, current_user: CurrentUser
):
    link = delivery_service.download_url(db, contract_id, deliverable_id, current_user)
    return SignedLink(url=link.url, expires_at=link.expires_at)


@router.post("/{contract_id}/revision", response_model=ContractDetail)
def request_revision(
    contract_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
    idempotency_key: IdempotencyKey = None,
):
    """Poster only. Sends delivered work back, up to the revision limit."""
    return _act(
        db,
        current_user,
        idempotency_key,
        f"POST /contracts/{contract_id}/revision",
        {},
        lambda: delivery_service.request_revision(db, contract_id, current_user),
    )


@router.post("/{contract_id}/confirm", response_model=ContractDetail)
def confirm(
    contract_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
    idempotency_key: IdempotencyKey = None,
):
    """Poster only. Accepts the work and releases escrow to the worker."""
    return _act(
        db,
        current_user,
        idempotency_key,
        f"POST /contracts/{contract_id}/confirm",
        {},
        lambda: delivery_service.confirm(db, contract_id, current_user),
    )


@router.post("/{contract_id}/dispute", response_model=ContractDetail)
def raise_dispute(
    contract_id: uuid.UUID,
    payload: DisputeCreate,
    db: DbSession,
    current_user: CurrentUser,
    idempotency_key: IdempotencyKey = None,
):
    """Either party, on delivered work. Funds stay in escrow until an administrator rules."""
    return _act(
        db,
        current_user,
        idempotency_key,
        f"POST /contracts/{contract_id}/dispute",
        payload.model_dump(mode="json"),
        lambda: delivery_service.raise_dispute(db, contract_id, current_user, payload.reason),
    )


@router.post(
    "/{contract_id}/ratings", response_model=ContractDetail, status_code=status.HTTP_201_CREATED
)
def rate_contract(
    contract_id: uuid.UUID, payload: RatingCreate, db: DbSession, current_user: CurrentUser
):
    """Either party, once the contract has settled: rate the other, 1 to 5, once (FR-8.6)."""
    rating_service.rate(
        db, contract_id, current_user, score=payload.score, comment=payload.comment
    )
    contract = contract_service.get_for_user(db, contract_id, current_user)
    db.expire(contract)  # the identity map still holds the pre-rating copy
    return contract_detail(db, contract)
