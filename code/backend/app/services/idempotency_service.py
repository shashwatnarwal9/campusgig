"""Idempotency keys for requests that move money (FR-7.5).

Order of operations, per SRS Figure 2.7: look the key up and replay a stored
answer if there is one; otherwise claim the key, perform the operation and
store its response, and commit all three together. A concurrent request with the
same key blocks on the claim and then replays. If the operation fails, the claim
rolls back with it, so the client may retry with the same key.
"""

import hashlib
import json
from collections.abc import Callable
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import IdempotencyKeyReused
from app.models.ledger import IdempotencyKey
from app.models.user import User
from app.repositories import idempotency_repo

Body = dict[str, Any]


def _request_hash(endpoint: str, payload: Body) -> str:
    canonical = json.dumps({"endpoint": endpoint, "payload": payload}, sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _replay(record: IdempotencyKey, request_hash: str) -> Body:
    if record.request_hash != request_hash or record.response_body is None:
        raise IdempotencyKeyReused()
    return record.response_body


def run(
    db: Session,
    *,
    user: User,
    key: str | None,
    endpoint: str,
    payload: Body,
    operation: Callable[[], Body],
) -> Body:
    """Run `operation` once per key and commit. `operation` must not commit."""
    if key is None:
        try:
            body = operation()
            db.commit()
        except Exception:
            db.rollback()
            raise
        return body

    request_hash = _request_hash(endpoint, payload)
    existing = idempotency_repo.get(db, user.id, key)
    if existing is not None:
        return _replay(existing, request_hash)

    try:
        record = idempotency_repo.claim(
            db, user_id=user.id, key=key, endpoint=endpoint, request_hash=request_hash
        )
    except IntegrityError:
        # Another request claimed this key and has now committed its answer.
        db.rollback()
        existing = idempotency_repo.get(db, user.id, key)
        if existing is None:
            raise
        return _replay(existing, request_hash)

    try:
        body = operation()
        record.response_body = body
        db.commit()
    except Exception:
        db.rollback()
        raise
    return body
