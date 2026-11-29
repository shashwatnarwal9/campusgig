"""Aggregate counts for the platform statistics (dashboard and admin overview)."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.application import Application
from app.models.contract import Contract
from app.models.delivery import Dispute
from app.models.gig import Gig
from app.models.rating import Rating
from app.models.user import User, UserRole


def count_users(db: Session, *, since: datetime | None = None) -> int:
    query = select(func.count()).select_from(User)
    if since is not None:
        query = query.where(User.created_at >= since)
    return db.scalar(query) or 0


def count_by_role(db: Session) -> dict[str, int]:
    rows = db.execute(select(User.role, func.count()).group_by(User.role)).all()
    counts = {role.value: 0 for role in UserRole}
    counts.update({role.value: int(count) for role, count in rows})
    return counts


def _grouped(db: Session, column) -> dict[str, int]:
    rows = db.execute(select(column, func.count()).group_by(column)).all()
    return {str(value): int(count) for value, count in rows}


def gigs_by_state(db: Session) -> dict[str, int]:
    return _grouped(db, Gig.state)


def applications_by_status(db: Session) -> dict[str, int]:
    return _grouped(db, Application.status)


def contracts_by_status(db: Session) -> dict[str, int]:
    return _grouped(db, Contract.status)


def open_disputes(db: Session) -> int:
    query = select(func.count()).select_from(Dispute).where(Dispute.outcome.is_(None))
    return db.scalar(query) or 0


def ratings(db: Session) -> tuple[int, float | None]:
    count, average = db.execute(select(func.count(Rating.id), func.avg(Rating.score))).one()
    return int(count), (round(float(average), 2) if average is not None else None)
