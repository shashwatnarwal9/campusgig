"""Administrator actions outside dispute rulings (SRS FR-8.8, FR-2.8).

Every action here writes its audit entry in the same transaction (NFR-20).
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.errors import CannotChangeOwnRole, GigCannotBeTakenDown, GigNotFound, UserNotFound
from app.models.audit import AuditAction, AuditEntry
from app.models.gig import Gig, GigState
from app.models.user import User, UserRole
from app.repositories import application_repo, audit_repo, gig_repo, user_repo
from app.services.gig_service import MAX_PAGE_SIZE


def _commit(db: Session) -> None:
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise


def take_down_gig(db: Session, gig_id: uuid.UUID, admin: User, reason: str) -> Gig:
    """FR-8.8: remove a prohibited gig from the board.

    Only an open gig: once awarded, money is in escrow and the contract's own
    dispute route is how it gets unwound. Pending applicants are declined.
    """
    try:
        gig = gig_repo.get_for_update(db, gig_id)
        if gig is None:
            raise GigNotFound()
        if gig.state is not GigState.OPEN:
            raise GigCannotBeTakenDown()
        gig.state = GigState.TAKEN_DOWN
        gig.takedown_reason = reason
        gig.taken_down_by_id = admin.id
        gig.taken_down_at = datetime.now(UTC)
        application_repo.reject_pending_for_gig(db, gig.id)
        audit_repo.record(
            db,
            action=AuditAction.GIG_TAKEN_DOWN,
            target_type="gig",
            target_id=gig.id,
            actor_id=admin.id,
            details={"title": gig.title, "poster_id": str(gig.poster_id), "reason": reason},
        )
    except Exception:
        db.rollback()
        raise
    _commit(db)
    db.refresh(gig)
    return gig


def set_role(db: Session, user_id: uuid.UUID, admin: User, role: UserRole) -> User:
    """FR-2.8: only an existing administrator assigns administrator capability,
    and every change is audited. An administrator cannot change their own role,
    which also means the last administrator can never be demoted."""
    if user_id == admin.id:
        raise CannotChangeOwnRole()
    try:
        user = user_repo.get_for_update(db, user_id)
        if user is None:
            raise UserNotFound()
        previous = user.role
        if previous is not role:
            user.role = role
            audit_repo.record(
                db,
                action=AuditAction.ROLE_CHANGED,
                target_type="user",
                target_id=user.id,
                actor_id=admin.id,
                details={"from": previous.value, "to": role.value, "roll_no": user.roll_no},
            )
    except Exception:
        db.rollback()
        raise
    _commit(db)
    db.refresh(user)
    return user


def list_users(
    db: Session, *, q: str | None, role: UserRole | None, page: int, page_size: int
) -> tuple[list[User], int, int]:
    page_size = min(page_size, MAX_PAGE_SIZE)
    items, total = user_repo.search(
        db, q=(q.strip() or None) if q else None, role=role, page=page, page_size=page_size
    )
    return items, total, max(1, -(-total // page_size))


AUDIT_GROUPS = {
    "money": [action.value for action in AuditAction if action.value.startswith("LEDGER_")],
    "admin": [
        AuditAction.DISPUTE_RESOLVED.value,
        AuditAction.GIG_TAKEN_DOWN.value,
        AuditAction.ROLE_CHANGED.value,
        AuditAction.RECONCILIATION_RUN.value,
    ],
}


def audit_log(
    db: Session, *, group: str | None, action: str | None, page: int, page_size: int
) -> tuple[list[AuditEntry], int, int]:
    page_size = min(page_size, MAX_PAGE_SIZE)
    actions = [action] if action else AUDIT_GROUPS.get(group or "", None)
    items, total = audit_repo.list_page(db, actions=actions, page=page, page_size=page_size)
    return items, total, max(1, -(-total // page_size))
