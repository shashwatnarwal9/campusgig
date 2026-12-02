# Week 7 : Resumes Were Public Files

# Authenticated Media

## Error:

The code audit of 27 October 2026 reported:

> SEC-002 Public static access to uploaded resumes.
> Any holder of a resume URL can retrieve the file
> without login.

## Relevant Context

Avatars and resumes were served by a public static
mount, along these lines:

``` python
app.mount("/media", StaticFiles(directory=settings.media_root), name="media")
```

The file names were random UUIDs, but a link copied into
a chat group was enough to download a student's resume
with no account at all.

## Key Observation

An unguessable name is only half a control.  A resume
contains personal details, so reading it should also
require being a signed-in member of the platform
(FR-5.8, NFR-18).

## Solution

The static mount was replaced by a route that requires a
session (`app/api/media.py`):

``` python
@router.get("/media/{relative_path:path}")
def media(relative_path: str, _current_user: CurrentUser):
    source, content_type = storage_service.open_media(relative_path)
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"}
    ...
```

`open_media` accepts only paths matching the generated
pattern `^(avatars|resumes)/[0-9a-f]{32}\.(jpg|png|gif|webp|pdf)$`,
so a request path cannot escape the store.

**Because**

A leaked link alone no longer exposes a resume: the
request also needs a valid session cookie.
