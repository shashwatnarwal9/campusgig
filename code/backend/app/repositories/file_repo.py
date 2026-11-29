import hashlib

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.stored_file import StoredFile


def insert_once(db: Session, bucket: str, key: str, content: bytes) -> bool:
    """Store bytes under a key that must not exist yet. False if it already did."""
    result = db.execute(
        insert(StoredFile)
        .values(
            bucket=bucket,
            key=key,
            content=content,
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
        )
        .on_conflict_do_nothing(index_elements=["bucket", "key"])
        # rowcount is not reliable for ORM-level inserts (it can be -1), so ask
        # the database which row, if any, was written.
        .returning(StoredFile.key)
    )
    return result.scalar() is not None


def read(db: Session, bucket: str, key: str) -> bytes | None:
    return db.scalar(
        select(StoredFile.content).where(StoredFile.bucket == bucket, StoredFile.key == key)
    )


def remove(db: Session, bucket: str, key: str) -> None:
    db.execute(delete(StoredFile).where(StoredFile.bucket == bucket, StoredFile.key == key))
