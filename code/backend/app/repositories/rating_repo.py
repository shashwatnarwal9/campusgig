import uuid
from collections.abc import Iterable

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.contract import Contract, ContractStatus
from app.models.gig import Gig
from app.models.rating import Rating

SETTLED = (ContractStatus.RELEASED, ContractStatus.REFUNDED, ContractStatus.SPLIT)
PAID_TO_WORKER = (ContractStatus.RELEASED, ContractStatus.SPLIT)


def create(
    db: Session,
    *,
    contract_id: uuid.UUID,
    rater_id: uuid.UUID,
    ratee_id: uuid.UUID,
    score: int,
    comment: str | None,
) -> Rating:
    rating = Rating(
        contract_id=contract_id,
        rater_id=rater_id,
        ratee_id=ratee_id,
        score=score,
        comment=comment,
    )
    db.add(rating)
    db.flush()
    return rating


def score_counts(
    db: Session, user_ids: Iterable[uuid.UUID]
) -> list[tuple[uuid.UUID, str, int, int]]:
    """(ratee, capacity, score, count) over ratings on settled contracts only.

    Capacity is "worker" when the ratee did the work on that contract and
    "poster" when they posted it, read from the contract, not stored.
    """
    capacity = case((Contract.worker_id == Rating.ratee_id, "worker"), else_="poster")
    rows = db.execute(
        select(Rating.ratee_id, capacity, Rating.score, func.count())
        .join(Contract, Rating.contract_id == Contract.id)
        .where(Rating.ratee_id.in_(list(user_ids)), Contract.status.in_(SETTLED))
        .group_by(Rating.ratee_id, capacity, Rating.score)
    ).all()
    return [(ratee, role, int(score), int(count)) for ratee, role, score, count in rows]


def settled_as_worker(
    db: Session, user_ids: Iterable[uuid.UUID]
) -> list[tuple[uuid.UUID, ContractStatus, int]]:
    rows = db.execute(
        select(Contract.worker_id, Contract.status, func.count())
        .where(Contract.worker_id.in_(list(user_ids)), Contract.status.in_(SETTLED))
        .group_by(Contract.worker_id, Contract.status)
    ).all()
    return [(worker, status, int(count)) for worker, status, count in rows]


def settled_as_poster(db: Session, user_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(Gig.poster_id, func.count())
        .select_from(Contract)
        .join(Gig, Contract.gig_id == Gig.id)
        .where(Gig.poster_id.in_(list(user_ids)), Contract.status.in_(SETTLED))
        .group_by(Gig.poster_id)
    ).all()
    return {poster: int(count) for poster, count in rows}


def recent_with_comments(
    db: Session, user_id: uuid.UUID, limit: int = 5
) -> list[tuple[Rating, str]]:
    capacity = case((Contract.worker_id == Rating.ratee_id, "worker"), else_="poster")
    rows = (
        db.execute(
            select(Rating, capacity)
            .join(Contract, Rating.contract_id == Contract.id)
            .where(
                Rating.ratee_id == user_id,
                Rating.comment.is_not(None),
                Contract.status.in_(SETTLED),
            )
            .order_by(Rating.created_at.desc(), Rating.id)
            .limit(limit)
        )
        .unique()
        .all()
    )
    return [(rating, role) for rating, role in rows]
