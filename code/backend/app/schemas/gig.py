import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.gig import GigCategory, GigState
from app.schemas.user import PosterPublic


class GigSummary(BaseModel):
    """Card-sized view used by the dashboard listing."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    category: GigCategory
    short_description: str
    budget: Decimal
    deadline: datetime
    duration_days: int | None
    state: GigState
    created_at: datetime
    poster: PosterPublic


class GigDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    category: GigCategory
    description: str
    budget: Decimal
    deadline: datetime
    duration_days: int | None
    state: GigState
    created_at: datetime
    updated_at: datetime
    poster: PosterPublic
    # Set when an administrator took the gig down; only its poster and
    # administrators can still open a gig in that state.
    takedown_reason: str | None = None
    taken_down_at: datetime | None = None


def _future(value: datetime) -> datetime:
    # Naive datetimes are treated as UTC rather than rejected: the browser
    # sends an ISO string and we care about the instant, not the notation.
    moment = value if value.tzinfo else value.replace(tzinfo=UTC)
    if moment <= datetime.now(UTC):
        raise ValueError("Deadline must be in the future")
    return moment


Title = Annotated[str, Field(min_length=5, max_length=200), AfterValidator(str.strip)]
Description = Annotated[str, Field(min_length=20, max_length=5000), AfterValidator(str.strip)]
Budget = Annotated[Decimal, Field(gt=0, le=1_000_000, decimal_places=2)]
Duration = Annotated[int, Field(ge=1, le=365)]


class GigCreate(BaseModel):
    """What a student may set when posting. Poster and state are never taken
    from the request: the poster is the session user and new gigs are OPEN."""

    title: Title
    description: Description
    category: GigCategory
    budget: Budget
    deadline: datetime
    duration_days: Duration | None = None

    @field_validator("deadline")
    @classmethod
    def _deadline_in_future(cls, value: datetime) -> datetime:
        return _future(value)


class GigUpdate(BaseModel):
    """Edit an open, unawarded gig (FR-3.7). Only the fields sent are changed;
    `duration_days` may be sent as null to clear it. Poster and state stay
    out of reach, exactly as on creation."""

    title: Title | None = None
    description: Description | None = None
    category: GigCategory | None = None
    budget: Budget | None = None
    deadline: datetime | None = None
    duration_days: Duration | None = None

    @field_validator("deadline")
    @classmethod
    def _deadline_in_future(cls, value: datetime | None) -> datetime | None:
        return None if value is None else _future(value)

    @model_validator(mode="after")
    def _something_to_change(self) -> "GigUpdate":
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change")
        for field in ("title", "description", "category", "budget", "deadline"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be cleared")
        return self
