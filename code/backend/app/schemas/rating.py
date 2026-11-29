import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.schemas.user import PosterPublic


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class RatingCreate(BaseModel):
    score: Annotated[int, Field(strict=True, ge=1, le=5)]
    comment: Annotated[
        str | None, Field(default=None, max_length=1000), AfterValidator(_blank_to_none)
    ] = None


class RatingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    contract_id: uuid.UUID
    score: int
    comment: str | None
    created_at: datetime
    rater: PosterPublic
    ratee: PosterPublic


class CapacityReputation(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ratings_count: int
    average_score: float | None


class RecentRating(BaseModel):
    """A comment left on this student, without naming who left it."""

    score: int
    comment: str | None
    capacity: Literal["worker", "poster"]
    created_at: datetime


class ReputationSummary(BaseModel):
    """Derived from settled contracts on every read (FR-8.7); never stored."""

    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    ratings_count: int
    average_score: float | None
    as_worker: CapacityReputation
    as_poster: CapacityReputation
    distribution: dict[str, int]
    settled_as_worker: int
    settled_as_poster: int
    paid_as_worker: int
    recent: list[RecentRating] = []


def reputation_out(reputation) -> ReputationSummary:
    """Shape a service-layer Reputation for the API."""
    return ReputationSummary(
        user_id=reputation.user_id,
        ratings_count=reputation.ratings_count,
        average_score=reputation.average_score,
        as_worker=CapacityReputation.model_validate(reputation.as_worker),
        as_poster=CapacityReputation.model_validate(reputation.as_poster),
        distribution=reputation.distribution,
        settled_as_worker=reputation.settled_as_worker,
        settled_as_poster=reputation.settled_as_poster,
        paid_as_worker=reputation.paid_as_worker,
        recent=[
            RecentRating(
                score=rating.score,
                comment=rating.comment,
                capacity=capacity,
                created_at=rating.created_at,
            )
            for rating, capacity in reputation.recent
        ],
    )
