import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession, IdempotencyKey
from app.models.application import ApplicationStatus
from app.schemas.application import (
    ApplicationStatusUpdate,
    ApplicationSummary,
    CounterOffer,
    GigApplicant,
    MyApplication,
    MyApplications,
)
from app.services import application_service, idempotency_service
from app.services.gig_service import MAX_PAGE_SIZE

router = APIRouter(prefix="/applications", tags=["applications"])


@router.get("/me", response_model=MyApplications)
def my_applications(
    db: DbSession,
    current_user: CurrentUser,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 12,
    status: ApplicationStatus | None = None,
):
    """Everything the Applied Gigs page needs in one round trip: the totals and
    the list they describe, so the two can never disagree on screen."""
    items, total, total_pages = application_service.list_mine(
        db, current_user, status=status, page=page, page_size=page_size
    )
    summary = application_service.my_summary(db, current_user)
    return MyApplications(
        summary=ApplicationSummary(**summary),
        items=[MyApplication.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
    )


@router.patch("/{application_id}", response_model=MyApplication)
def update_status(
    application_id: uuid.UUID,
    payload: ApplicationStatusUpdate,
    db: DbSession,
    current_user: CurrentUser,
    idempotency_key: IdempotencyKey = None,
):
    """Poster-only. The applicant cannot promote their own application.

    Accepting moves the agreed amount into escrow, so a retry carrying the same
    Idempotency-Key replays the first answer instead of deciding twice.
    """

    def operation() -> dict:
        application = application_service.decide(
            db, application_id, current_user, payload.status
        )
        return MyApplication.model_validate(application).model_dump(mode="json")

    return idempotency_service.run(
        db,
        user=current_user,
        key=idempotency_key,
        endpoint=f"PATCH /applications/{application_id}",
        payload=payload.model_dump(mode="json"),
        operation=operation,
    )


@router.post("/{application_id}/withdraw", response_model=MyApplication)
def withdraw(application_id: uuid.UUID, db: DbSession, current_user: CurrentUser):
    """Applicant only, before the application is accepted (FR-4.8)."""
    return application_service.withdraw(db, application_id, current_user)


@router.post("/{application_id}/counter", response_model=GigApplicant)
def counter_offer(
    application_id: uuid.UUID, payload: CounterOffer, db: DbSession, current_user: CurrentUser
):
    """Poster only. Proposes a different price; it binds once the applicant accepts it."""
    return application_service.counter_offer(
        db, application_id, current_user, payload.amount_paise
    )


@router.post("/{application_id}/accept-counter", response_model=MyApplication)
def accept_counter(application_id: uuid.UUID, db: DbSession, current_user: CurrentUser):
    """Applicant only. The poster's counter-offer becomes the applicant's bid (FR-4.9)."""
    return application_service.accept_counter(db, application_id, current_user)
