"""Private object store for deliverables, reached only through signed URLs.

This stands in for S3 or MinIO presigned URLs (SRS Figure 2.8): the API hands a
participant a short-lived link, the file travels straight to that link, and the
database records only the object key and the content hash. Swapping in a real
object store is a change to this module alone.

Objects live under DELIVERABLE_ROOT, never under the public MEDIA_ROOT, and an
object is written once: a second upload to the same key is refused, so evidence
cannot be replaced after the fact.

With STORAGE_BACKEND=database the bytes go to the `stored_files` table instead
(bucket "deliverables"), where the primary key gives the same write-once rule
and a trigger forbids deleting evidence. Keys, signatures and hashing are
identical for both backends.

ponytail: an upload that is never committed as a deliverable leaves an orphan
file. Harmless at this scale; a periodic cleanup belongs with real object storage.
"""

import hashlib
import hmac
import os
import re
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

from app.core.config import settings
from app.core.errors import FileTooLarge, InvalidSignature, ObjectAlreadyExists, UploadNotFound
from app.db.session import SessionLocal
from app.repositories import file_repo

# Server-generated keys only, so a key can never carry a path or "..".
KEY_PATTERN = re.compile(r"^contracts/[0-9a-f]{32}/[0-9a-f]{32}$")
CHUNK = 64 * 1024
BUCKET = "deliverables"


@dataclass(frozen=True)
class StoredObject:
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class SignedUrl:
    url: str
    expires_at: datetime


def new_key(contract_id: uuid.UUID) -> str:
    return f"contracts/{contract_id.hex}/{uuid.uuid4().hex}"


def belongs_to(key: str, contract_id: uuid.UUID) -> bool:
    return bool(KEY_PATTERN.match(key)) and key.startswith(f"contracts/{contract_id.hex}/")


def _in_database() -> bool:
    return settings.storage_backend == "database"


def _too_large() -> FileTooLarge:
    return FileTooLarge(
        f"A deliverable must be at most {settings.max_deliverable_bytes // (1024 * 1024)} MB."
    )


def _path(key: str) -> Path:
    if not KEY_PATTERN.match(key):
        raise InvalidSignature()
    return Path(settings.deliverable_root) / key


def _signing_key() -> bytes:
    # Derived, so the session secret itself is never used for a second purpose.
    return hashlib.sha256(b"campusgig-object-store\x00" + settings.auth_secret.encode()).digest()


def _signature(method: str, key: str, expires: int, filename: str) -> str:
    message = f"{method}\n{key}\n{expires}\n{filename}".encode()
    return hmac.new(_signing_key(), message, hashlib.sha256).hexdigest()


def signed_url(method: str, key: str, *, filename: str = "") -> SignedUrl:
    """A path (relative to the API origin) valid for SIGNED_URL_TTL_SECONDS."""
    expires = int(time.time()) + settings.signed_url_ttl_seconds
    query = {"expires": expires, "signature": _signature(method, key, expires, filename)}
    if filename:
        query["filename"] = filename
    return SignedUrl(
        url=f"{settings.api_v1_prefix}/storage/{key}?{urlencode(query)}",
        expires_at=datetime.fromtimestamp(expires, UTC),
    )


def verify(method: str, key: str, expires: int, signature: str, filename: str = "") -> None:
    if not KEY_PATTERN.match(key) or expires < time.time():
        raise InvalidSignature()
    expected = _signature(method, key, expires, filename)
    if not hmac.compare_digest(expected, signature):
        raise InvalidSignature()


async def _write_database(key: str, chunks: AsyncIterator[bytes]) -> StoredObject:
    if not KEY_PATTERN.match(key):
        raise InvalidSignature()
    buffer = bytearray()
    async for chunk in chunks:
        buffer.extend(chunk)
        if len(buffer) > settings.max_deliverable_bytes:
            raise _too_large()
    if not buffer:
        raise UploadNotFound("The uploaded file was empty.")
    content = bytes(buffer)
    with SessionLocal() as db:
        # ON CONFLICT DO NOTHING: of two racing uploads exactly one row wins.
        if not file_repo.insert_once(db, BUCKET, key, content):
            raise ObjectAlreadyExists()
        db.commit()
    return StoredObject(sha256=hashlib.sha256(content).hexdigest(), size_bytes=len(content))


async def write(key: str, chunks: AsyncIterator[bytes]) -> StoredObject:
    if _in_database():
        return await _write_database(key, chunks)
    path = _path(key)
    if path.exists():
        raise ObjectAlreadyExists()
    path.parent.mkdir(parents=True, exist_ok=True)

    partial = path.with_name(f"{path.name}.{uuid.uuid4().hex}.part")
    digest = hashlib.sha256()
    size = 0
    try:
        with partial.open("wb") as out:
            async for chunk in chunks:
                size += len(chunk)
                if size > settings.max_deliverable_bytes:
                    raise _too_large()
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise UploadNotFound("The uploaded file was empty.")
        # A hard link fails if the key already exists, so of two racing
        # uploads exactly one wins and the stored object is never replaced.
        try:
            os.link(partial, path)
        except FileExistsError as exc:
            raise ObjectAlreadyExists() from exc
    finally:
        partial.unlink(missing_ok=True)
    return StoredObject(sha256=digest.hexdigest(), size_bytes=size)


def _read_database(key: str) -> bytes | None:
    if not KEY_PATTERN.match(key):
        raise InvalidSignature()
    with SessionLocal() as db:
        return file_repo.read(db, BUCKET, key)


def stat(key: str) -> StoredObject | None:
    """Hash the stored object afresh rather than trusting anything recorded at upload."""
    if _in_database():
        content = _read_database(key)
        if content is None:
            return None
        return StoredObject(sha256=hashlib.sha256(content).hexdigest(), size_bytes=len(content))
    path = _path(key)
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
    return StoredObject(sha256=digest.hexdigest(), size_bytes=path.stat().st_size)


def path_for_download(key: str) -> Path:
    path = _path(key)
    if not path.is_file():
        raise UploadNotFound("That file is no longer available.")
    return path


def for_download(key: str) -> Path | bytes:
    """A path on disk for the local backend, the bytes for the database backend."""
    if _in_database():
        content = _read_database(key)
        if content is None:
            raise UploadNotFound("That file is no longer available.")
        return content
    return path_for_download(key)
