import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.contract import ContractStatus
from app.models.delivery import DisputeOutcome
from app.schemas.contract import ContractDetail, DeliverableOut, DisputeOut
from app.schemas.user import PosterPublic


class DisputeSummary(BaseModel):
    """One row in the administrator's queue."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    contract_id: uuid.UUID
    gig_title: str
    amount_paise: int
    contract_status: ContractStatus
    reason: str
    raised_by: PosterPublic | None
    outcome: DisputeOutcome | None
    created_at: datetime
    resolved_at: datetime | None


class EvidenceFile(DeliverableOut):
    """A deliverable as evidence: its stored hash plus a fresh short-lived link,
    so the administrator can check the download against the recorded hash."""

    download_url: str
    download_expires_at: datetime


class TimelineEvent(BaseModel):
    at: datetime
    kind: Literal["STATUS", "DELIVERABLE", "DISPUTE", "RULING"]
    actor: PosterPublic | None
    title: str
    detail: str | None = None
    deliverable: EvidenceFile | None = None


class DisputeCase(BaseModel):
    """Everything needed to rule from recorded evidence (FR-8.4)."""

    dispute: DisputeOut
    contract: ContractDetail
    timeline: list[TimelineEvent]


class DisputeResolve(BaseModel):
    outcome: DisputeOutcome
    # Required for SPLIT only: whole paise to the worker, the rest back to the poster.
    worker_share_paise: Annotated[int | None, Field(default=None, strict=True, gt=0)] = None
    note: Annotated[str, Field(min_length=10, max_length=2000)]
