import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.models.application import ApplicationStatus
from app.schemas.gig import GigSummary
from app.schemas.rating import ReputationSummary
from app.schemas.user import PosterPublic

# Same ceiling as a gig budget (Rs 10,00,000), in whole paise.
MAX_BID_PAISE = 1_000_000_00
Paise = Annotated[int, Field(strict=True, gt=0, le=MAX_BID_PAISE)]


class ApplicationCreate(BaseModel):
    message: Annotated[str | None, Field(default=None, max_length=1000)] = None
    # Omit to apply at the posted budget (FR-4.9).
    bid_paise: Paise | None = None


class CounterOffer(BaseModel):
    amount_paise: Paise


class ApplicationStatusUpdate(BaseModel):
    status: ApplicationStatus


class MyApplication(BaseModel):
    """The applicant's own view: their application plus the gig it is for."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: ApplicationStatus
    message: str | None
    bid_paise: int | None
    counter_paise: int | None
    # What an award would pay right now: the bid, or the budget without one.
    offer_paise: int
    created_at: datetime
    updated_at: datetime
    gig: GigSummary


class GigApplicant(BaseModel):
    """The poster's view of who applied. Same safe fields as a gig's poster."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: ApplicationStatus
    message: str | None
    bid_paise: int | None
    counter_paise: int | None
    offer_paise: int
    created_at: datetime
    applicant: PosterPublic
    # The applicant's track record, so the poster can choose (FR-8.7).
    reputation: ReputationSummary | None = None


class ApplicationSummary(BaseModel):
    total: int
    applied: int
    accepted: int
    rejected: int
    completed: int
    withdrawn: int
    # What escrow has paid this student, read from the ledger.
    earned: Decimal
    in_progress_value: Decimal


class MyApplications(BaseModel):
    summary: ApplicationSummary
    items: list[MyApplication]
    page: int
    page_size: int
    total: int
    total_pages: int
