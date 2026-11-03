import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ledger import IdempotencyKey


def get(db: Session, user_id: uuid.UUID, key: str) -> IdempotencyKey | None:
    return db.scalar(
        select(IdempotencyKey).where(IdempotencyKey.user_id == user_id, IdempotencyKey.key == key)
    )


def claim(
    db: Session, *, user_id: uuid.UUID, key: str, endpoint: str, request_hash: str
) -> IdempotencyKey:
    """Insert the key before the operation runs. A concurrent request with the
    same key blocks on the unique index here until this transaction ends."""
    record = IdempotencyKey(user_id=user_id, key=key, endpoint=endpoint, request_hash=request_hash)
    db.add(record)
    db.flush()
    return record
