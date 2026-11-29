import re
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.models.contract import ContractStatus
from app.models.delivery import DisputeOutcome
from app.models.gig import GigCategory
from app.schemas.rating import RatingOut
from app.schemas.user import PosterPublic


def _display_filename(value: str) -> str:
    """Keep only the last path segment and drop control characters. The name is
    shown to people and sent in Content-Disposition; storage never uses it."""
    name = re.split(r"[\\/]", value)[-1]
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    if not name:
        raise ValueError("A file name is required.")
    return name[:200]


class ContractSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    gig_id: uuid.UUID
    status: ContractStatus
    gig_title: str
    amount_paise: int
    created_at: datetime
    poster: PosterPublic
    worker: PosterPublic


class ContractHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    previous_status: ContractStatus
    new_status: ContractStatus
    # Null when the system acted, such as a release when the confirmation window closed.
    actor: PosterPublic | None
    created_at: datetime


class DeliverableOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    size_bytes: int
    sha256: str
    note: str | None
    created_at: datetime
    uploader: PosterPublic


class DisputeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reason: str
    created_at: datetime
    # Null when the sweeper opened it because the delivery deadline passed.
    raised_by: PosterPublic | None
    outcome: DisputeOutcome | None
    worker_share_paise: int | None
    resolution_note: str | None
    resolved_at: datetime | None


class ContractDetail(ContractSummary):
    application_id: uuid.UUID
    gig_description: str
    gig_category: GigCategory
    deadline: datetime
    duration_days: int | None
    confirmation_deadline: datetime | None
    revisions_used: int
    updated_at: datetime
    history: list[ContractHistoryItem]
    deliverables: list[DeliverableOut]
    dispute: DisputeOut | None
    # Each party's rating of the other, once the contract has settled (FR-8.6).
    ratings: list[RatingOut] = []
    max_revisions: int = 0
    # What is still in escrow for this contract, from the ledger.
    escrow_held_paise: int = 0


class SignedLink(BaseModel):
    """A short-lived URL, relative to the API origin."""

    url: str
    expires_at: datetime


class UploadTicket(SignedLink):
    object_key: str
    max_bytes: int


class UploadReceipt(BaseModel):
    object_key: str
    sha256: str
    size_bytes: int


class DeliverableSubmit(BaseModel):
    object_key: Annotated[str, Field(min_length=1, max_length=200)]
    sha256: Annotated[str, Field(pattern=r"^[0-9a-fA-F]{64}$")]
    filename: Annotated[str, Field(min_length=1, max_length=500), AfterValidator(_display_filename)]
    note: Annotated[str | None, Field(default=None, max_length=1000)] = None


class DisputeCreate(BaseModel):
    reason: Annotated[str, Field(min_length=10, max_length=2000)]
