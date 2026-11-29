from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.schemas.admin import PlatformStats
from app.services import stats_service

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("", response_model=PlatformStats)
def platform_stats(db: DbSession, _current_user: CurrentUser):
    """Registered users and other platform totals, counted live. Any signed-in student;
    like every data endpoint it needs a session (SRS: visitors reach only signup and login)."""
    return stats_service.platform(db)
