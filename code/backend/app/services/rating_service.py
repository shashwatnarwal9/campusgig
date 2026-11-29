"""Ratings (FR-8.6) and the derived reputation summary (FR-8.7).

A party rates the other once per settled contract. Reputation is never
stored: every read recomputes it from ratings joined to settled contracts, so
"recompute it at any time" holds by construction and it cannot drift from its
source. The database enforces the same rules again (migration 0008).
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AlreadyRated, ContractNotSettled, UserNotFound
from app.models.contract import ContractStatus
from app.models.rating import Rating
from app.models.user import User
from app.repositories import rating_repo, user_repo
from app.services import contract_service


@dataclass
class Capacity:
    ratings_count: int = 0
    score_total: int = 0

    @property
    def average_score(self) -> float | None:
        if not self.ratings_count:
            return None
        return round(self.score_total / self.ratings_count, 2)


@dataclass
class Reputation:
    user_id: uuid.UUID
    as_worker: Capacity = field(default_factory=Capacity)
    as_poster: Capacity = field(default_factory=Capacity)
    distribution: dict[str, int] = field(
        default_factory=lambda: {str(score): 0 for score in range(1, 6)}
    )
    settled_as_worker: int = 0
    settled_as_poster: int = 0
    # Settled contracts where escrow paid this student for the work.
    paid_as_worker: int = 0
    # (rating, capacity the ratee acted in), newest first, comments only.
    recent: list[tuple[Rating, str]] = field(default_factory=list)

    @property
    def ratings_count(self) -> int:
        return self.as_worker.ratings_count + self.as_poster.ratings_count

    @property
    def average_score(self) -> float | None:
        total = self.as_worker.score_total + self.as_poster.score_total
        return round(total / self.ratings_count, 2) if self.ratings_count else None


def rate(
    db: Session, contract_id: uuid.UUID, rater: User, *, score: int, comment: str | None
) -> Rating:
    """Rate the other party of a settled contract. One rating per party."""
    try:
        # Lock first, as every contract action does; a stranger gets a 404.
        contract = contract_service.lock_for_participant(db, contract_id, rater)
        if contract.status not in rating_repo.SETTLED:
            raise ContractNotSettled()
        poster_id = contract.gig.poster_id
        ratee_id = contract.worker_id if rater.id == poster_id else poster_id
        rating = rating_repo.create(
            db,
            contract_id=contract.id,
            rater_id=rater.id,
            ratee_id=ratee_id,
            score=score,
            comment=comment,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint == "uq_ratings_contract_rater":
            raise AlreadyRated() from exc
        raise
    except Exception:
        db.rollback()
        raise
    db.refresh(rating)
    return rating


def summaries(db: Session, user_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Reputation]:
    """Recompute reputation for several students in a fixed number of queries."""
    ids = list(dict.fromkeys(user_ids))
    result = {user_id: Reputation(user_id=user_id) for user_id in ids}
    if not ids:
        return result

    for ratee, capacity, score, count in rating_repo.score_counts(db, ids):
        summary = result[ratee]
        bucket = summary.as_worker if capacity == "worker" else summary.as_poster
        bucket.ratings_count += count
        bucket.score_total += score * count
        summary.distribution[str(score)] += count

    for worker, status, count in rating_repo.settled_as_worker(db, ids):
        result[worker].settled_as_worker += count
        if status in (ContractStatus.RELEASED, ContractStatus.SPLIT):
            result[worker].paid_as_worker += count

    for poster, count in rating_repo.settled_as_poster(db, ids).items():
        result[poster].settled_as_poster = count
    return result


def summary(db: Session, user_id: uuid.UUID) -> Reputation:
    if user_repo.get_by_id(db, user_id) is None:
        raise UserNotFound()
    reputation = summaries(db, [user_id])[user_id]
    reputation.recent = rating_repo.recent_with_comments(db, user_id)
    return reputation
