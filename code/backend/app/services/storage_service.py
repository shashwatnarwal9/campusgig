"""File storage for avatars and resumes.

Only the relative path ("avatars/<uuid>.png") is stored on the user row, so the
backend can change without a data migration (SRS data design rules). Two
backends sit behind the same functions:

- local: files on disk under MEDIA_ROOT. Right for one process.
- database: the `stored_files` table (bucket "media"), shared by every API
  instance and kept across redeploys, for serverless hosting (FR-5.8).

Either way files are served only to signed-in users, by `/media/{path}`.
"""

import re
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.core.config import settings
from app.core.errors import FileTooLarge, MediaNotFound, UnsupportedFileType
from app.db.session import SessionLocal
from app.repositories import file_repo

# Magic bytes, not the client-supplied content type. A browser will happily
# label a .exe as image/png; the first bytes of the file will not lie.
IMAGE_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\xff\xd8\xff", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
)
PDF_SIGNATURE = b"%PDF-"

CHUNK = 64 * 1024
BUCKET = "media"
# Only names this module generated, so a request path can never escape the store.
PATH_PATTERN = re.compile(r"^(avatars|resumes)/[0-9a-f]{32}\.(jpg|png|gif|webp|pdf)$")
CONTENT_TYPES = {
    "jpg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "pdf": "application/pdf",
}


def _detect_image(head: bytes) -> str | None:
    for signature, extension in IMAGE_SIGNATURES:
        if head.startswith(signature):
            return extension
    # WEBP is "RIFF....WEBP"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def _media_root() -> Path:
    return Path(settings.media_root)


def public_url(relative_path: str | None) -> str | None:
    return f"/media/{relative_path}" if relative_path else None


def _too_large(max_bytes: int) -> FileTooLarge:
    return FileTooLarge(f"File must be at most {max_bytes // (1024 * 1024)} MB.")


def _save_database(upload: UploadFile, relative: str, max_bytes: int) -> str:
    upload.file.seek(0)
    content = upload.file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise _too_large(max_bytes)
    with SessionLocal() as db:
        file_repo.insert_once(db, BUCKET, relative, content)
        db.commit()
    return relative


def _save(upload: UploadFile, folder: str, extension: str, max_bytes: int) -> str:
    if settings.storage_backend == "database":
        return _save_database(upload, f"{folder}/{uuid.uuid4().hex}.{extension}", max_bytes)

    directory = _media_root() / folder
    directory.mkdir(parents=True, exist_ok=True)

    # The client's filename is never used: it is attacker-controlled and can
    # carry path separators or a second extension.
    relative = f"{folder}/{uuid.uuid4().hex}.{extension}"
    destination = _media_root() / relative

    written = 0
    upload.file.seek(0)
    with destination.open("wb") as out:
        while chunk := upload.file.read(CHUNK):
            written += len(chunk)
            if written > max_bytes:
                out.close()
                destination.unlink(missing_ok=True)
                raise FileTooLarge(f"File must be at most {max_bytes // (1024 * 1024)} MB.")
            out.write(chunk)

    return relative


def save_avatar(upload: UploadFile) -> str:
    head = upload.file.read(16)
    extension = _detect_image(head)
    if extension is None:
        raise UnsupportedFileType("Profile picture must be a JPEG, PNG, GIF or WEBP image.")
    return _save(upload, "avatars", extension, settings.max_avatar_bytes)


def save_resume(upload: UploadFile) -> str:
    head = upload.file.read(8)
    if not head.startswith(PDF_SIGNATURE):
        raise UnsupportedFileType("Resume must be a PDF file.")
    return _save(upload, "resumes", "pdf", settings.max_resume_bytes)


def delete(relative_path: str | None) -> None:
    """Best effort. A leftover file is harmless; a crash mid-replace is not."""
    if not relative_path:
        return
    if settings.storage_backend == "database":
        with SessionLocal() as db:
            file_repo.remove(db, BUCKET, relative_path)
            db.commit()
        return
    (_media_root() / relative_path).unlink(missing_ok=True)


def open_media(relative_path: str) -> tuple[Path | bytes, str]:
    """The stored file (a path or its bytes) and its content type, or a 404."""
    match = PATH_PATTERN.match(relative_path)
    if not match:
        raise MediaNotFound()
    content_type = CONTENT_TYPES[match.group(2)]
    if settings.storage_backend == "database":
        with SessionLocal() as db:
            content = file_repo.read(db, BUCKET, relative_path)
        if content is None:
            raise MediaNotFound()
        return content, content_type
    path = _media_root() / relative_path
    if not path.is_file():
        raise MediaNotFound()
    return path, content_type
