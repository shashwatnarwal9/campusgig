"""Endpoints for the platform's own scheduler, not for people.

Serverless hosting has no long-running process for the sweeper thread, so the
host's cron (Vercel Cron) calls this with `Authorization: Bearer <CRON_SECRET>`.
"""

import hmac
from typing import Annotated

from fastapi import APIRouter, Header

from app.core.config import settings
from app.core.errors import NotAuthenticated
from app.jobs import sweeper

router = APIRouter(prefix="/internal", tags=["internal"], include_in_schema=False)


@router.get("/sweep")
def sweep(authorization: Annotated[str | None, Header()] = None) -> dict[str, int]:
    """One sweeper pass (Figure 3.1 transitions 6 and 8). Safe to call often."""
    expected = f"Bearer {settings.cron_secret}" if settings.cron_secret else None
    if expected is None or not hmac.compare_digest(authorization or "", expected):
        raise NotAuthenticated()
    return sweeper.run_once()
