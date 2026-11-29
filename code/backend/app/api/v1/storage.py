"""The signed-URL endpoints of the private object store.

No session is needed: like an S3 presigned URL, the signature is the permission,
and it is only ever issued to someone already authorised for that file.
"""

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import FileResponse, Response

from app.core.config import settings
from app.core.errors import FileTooLarge
from app.schemas.contract import UploadReceipt
from app.services import object_store

router = APIRouter(prefix="/storage", tags=["storage"])

Expires = Annotated[int, Query()]
Signature = Annotated[str, Query(max_length=128)]


@router.put("/{key:path}", response_model=UploadReceipt, status_code=status.HTTP_201_CREATED)
async def upload(key: str, request: Request, expires: Expires, signature: Signature):
    object_store.verify("PUT", key, expires, signature)
    declared = request.headers.get("content-length")
    # Checked before reading the body, so an oversized upload costs nothing.
    if declared and declared.isdigit() and int(declared) > settings.max_deliverable_bytes:
        raise FileTooLarge(
            f"A deliverable must be at most {settings.max_deliverable_bytes // (1024 * 1024)} MB."
        )
    stored = await object_store.write(key, request.stream())
    return UploadReceipt(object_key=key, sha256=stored.sha256, size_bytes=stored.size_bytes)


@router.get("/{key:path}")
def download(
    key: str,
    expires: Expires,
    signature: Signature,
    filename: Annotated[str, Query(max_length=200)] = "",
):
    object_store.verify("GET", key, expires, signature, filename)
    # Always an attachment of an opaque type, never rendered by the browser, so
    # an uploaded HTML or SVG file cannot run script on this origin.
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"}
    source = object_store.for_download(key)
    if isinstance(source, bytes):
        response = Response(source, media_type="application/octet-stream", headers=headers)
        response.headers["Content-Disposition"] = _attachment(filename or "deliverable")
        return response
    return FileResponse(
        source,
        media_type="application/octet-stream",
        filename=filename or "deliverable",
        headers=headers,
    )


def _attachment(filename: str) -> str:
    """The same header FileResponse builds: an ASCII fallback plus RFC 5987 UTF-8."""
    fallback = filename.encode("ascii", "replace").decode().replace('"', "")
    return f'attachment; filename="{fallback}"; filename*=utf-8\'\'{quote(filename)}'
