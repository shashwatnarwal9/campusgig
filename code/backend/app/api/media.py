"""Avatars and resumes, served to signed-in users only (SRS FR-5.8, NFR-18).

This replaces the old public static mount: the unguessable file name is still
required, but a session is now required as well, so a leaked link alone does
not expose a student's resume.
"""

from fastapi import APIRouter
from fastapi.responses import FileResponse, Response

from app.api.deps import CurrentUser
from app.services import storage_service

router = APIRouter(tags=["media"])


@router.get("/media/{relative_path:path}")
def media(relative_path: str, _current_user: CurrentUser):
    source, content_type = storage_service.open_media(relative_path)
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"}
    if isinstance(source, bytes):
        return Response(source, media_type=content_type, headers=headers)
    return FileResponse(source, media_type=content_type, headers=headers)
