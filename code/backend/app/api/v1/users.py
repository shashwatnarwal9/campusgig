import uuid

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.schemas.rating import ReputationSummary, reputation_out
from app.services import rating_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/{user_id}/reputation", response_model=ReputationSummary)
def reputation(user_id: uuid.UUID, db: DbSession, _current_user: CurrentUser):
    """Any signed-in student. Recomputed from settled contracts on every call (FR-8.7)."""
    return reputation_out(rating_service.summary(db, user_id))
