import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit import AuditAction, AuditEntry


def record(
    db: Session,
    *,
    action: AuditAction,
    target_type: str,
    target_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    details: dict[str, Any] | None = None,
) -> AuditEntry:
    """Append one entry. Never commits: it lands with the action it describes."""
    entry = AuditEntry(
        action=action.value,
        target_type=target_type,
        target_id=target_id,
        actor_id=actor_id,
        details=details or {},
    )
    db.add(entry)
    db.flush()
    return entry


def list_page(
    db: Session, *, actions: list[str] | None, page: int, page_size: int
) -> tuple[list[AuditEntry], int]:
    conditions = [AuditEntry.action.in_(actions)] if actions else []
    total = db.scalar(select(func.count()).select_from(AuditEntry).where(*conditions)) or 0
    rows = (
        db.scalars(
            select(AuditEntry)
            .where(*conditions)
            .order_by(AuditEntry.created_at.desc(), AuditEntry.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return list(rows), total
