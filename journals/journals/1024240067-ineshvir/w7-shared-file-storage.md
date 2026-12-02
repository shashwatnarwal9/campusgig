# Week 7 : Files on One Server's Disk

# A Storage Abstraction

## Error:

The code audit of 27 October 2026 reported:

> DB-002 Local file storage creates deployment consistency
> and orphan risks.  Replicas may not share files; DB/file
> updates can leave orphaned files.

## Relevant Context

Avatars, resumes and (soon) deliverables were written to
folders on the API server's disk.  Two instances would
each see only their own files, and a serverless host has
no persistent disk at all.

## Key Observation

The rest of the code should not care *where* bytes live.
If every read and write of a file goes through one module,
the backend can change without touching the services.

## Solution

All deliverable storage goes through
`app/services/object_store.py`, and media through
`storage_service.py`.  A setting chooses the backend
(`app/core/config.py`):

``` python
# Where uploaded files live. "local": MEDIA_ROOT and DELIVERABLE_ROOT on
# disk (one process). "database": the stored_files table, shared by every
# instance and kept across redeploys.
storage_backend: Literal["local", "database"] = "local"
```

Deliverables live outside the public media folder and are
reached only through signed URLs.  Migration `0010` later
added the `stored_files` table for the database backend.

**Because**

Development keeps simple local folders, while production
stores bytes in PostgreSQL, which every function instance
shares and which survives redeploys.  (Unused uploads are
still not cleaned up; that remains in the limitations.)
