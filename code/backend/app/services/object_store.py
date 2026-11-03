"""Private object store for deliverables, reached only through signed URLs.

This stands in for S3 or MinIO presigned URLs (SRS Figure 2.8): the API hands a
participant a short-lived link, the file travels straight to that link, and the
database records only the object key and the content hash. Swapping in a real
object store is a change to this module alone.

Objects live under DELIVERABLE_ROOT, never under the public MEDIA_ROOT, and an
object is written once: a second upload to the same key is refused, so evidence
cannot be replaced after the fact.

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

# Server-generated keys only, so a key can never carry a path or "..".
KEY_PATTERN = re.compile(r"^contracts/[0-9a-f]{32}/[0-9a-f]{32}$")
CHUNK = 64 * 1024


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


async def write(key: str, chunks: AsyncIterator[bytes]) -> StoredObject:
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
                    raise FileTooLarge(
                        f"A deliverable must be at most "
                        f"{settings.max_deliverable_bytes // (1024 * 1024)} MB."
                    )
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


def stat(key: str) -> StoredObject | None:
    """Hash the stored object afresh rather than trusting anything recorded at upload."""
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
