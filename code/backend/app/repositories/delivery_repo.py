import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.delivery import Deliverable, Dispute


def create_deliverable(
    db: Session,
    *,
    contract_id: uuid.UUID,
    uploader_id: uuid.UUID,
    object_key: str,
    sha256: str,
    size_bytes: int,
    filename: str,
    note: str | None,
) -> Deliverable:
    deliverable = Deliverable(
        contract_id=contract_id,
        uploader_id=uploader_id,
        object_key=object_key,
        sha256=sha256,
        size_bytes=size_bytes,
        filename=filename,
        note=note,
    )
    db.add(deliverable)
    db.flush()
    return deliverable


def get_deliverable(
    db: Session, contract_id: uuid.UUID, deliverable_id: uuid.UUID
) -> Deliverable | None:
    return db.scalar(
        select(Deliverable).where(
            Deliverable.id == deliverable_id, Deliverable.contract_id == contract_id
        )
    )


def create_dispute(
    db: Session, *, contract_id: uuid.UUID, raised_by_id: uuid.UUID | None, reason: str
) -> Dispute:
    dispute = Dispute(contract_id=contract_id, raised_by_id=raised_by_id, reason=reason)
    db.add(dispute)
    db.flush()
    return dispute


def get_dispute(db: Session, dispute_id: uuid.UUID) -> Dispute | None:
    return db.get(Dispute, dispute_id)


def list_disputes(
    db: Session, *, open_only: bool | None, page: int, page_size: int
) -> tuple[list[Dispute], int]:
    conditions = []
    if open_only is True:
        conditions.append(Dispute.outcome.is_(None))
    elif open_only is False:
        conditions.append(Dispute.outcome.is_not(None))
    total = db.scalar(select(func.count()).select_from(Dispute).where(*conditions)) or 0
    rows = (
        db.scalars(
            select(Dispute)
            .where(*conditions)
            .order_by(Dispute.created_at.asc(), Dispute.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return list(rows), total
