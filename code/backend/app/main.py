import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.api import media
from app.api.v1 import api_router
from app.api.v1 import health as health_router
from app.core.config import settings
from app.core.errors import DomainError
from app.jobs import sweeper

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def _error(status_code: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse(
        status_code=status_code, content={"detail": {"code": code, "message": message, **extra}}
    )


async def domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
    return _error(exc.status_code, exc.code, exc.message)


async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    fields = [
        {
            "field": ".".join(str(part) for part in error["loc"][1:]) or "body",
            "message": error["msg"],
        }
        for error in exc.errors()
    ]
    return _error(422, "validation_error", "Some fields need attention.", fields=fields)


async def http_error_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    """Reshape framework errors (404, 405, ...) into the same envelope as domain
    errors so the frontend has exactly one error format to parse."""
    detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
    return _error(exc.status_code, f"http_{exc.status_code}", detail)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Confirmation windows and missed deadlines settle on their own (Figure 3.1
    # transitions 6 and 8). Tests turn this off and call the sweeper directly.
    if settings.sweeper_enabled:
        thread, stop = sweeper.start_background()
        yield
        stop.set()
        thread.join(timeout=5)
    else:
        yield


def create_app() -> FastAPI:
    app = FastAPI(
        lifespan=lifespan,
        title="CampusGig API",
        version="0.1.0",
        description=(
            "University-only gig marketplace: auth, gigs, applications with bids, "
            "contracts, escrow on a double-entry ledger, delivery and disputes, ratings "
            "and reputation, and administration with an audit log (Milestones 1-8)."
        ),
    )

    if settings.sweeper_on_request:
        # Serverless: no thread outlives a request, so the clock is checked here.
        @app.middleware("http")
        async def sweep_when_due(request: Request, call_next):
            if request.url.path.startswith(settings.api_v1_prefix):
                await run_in_threadpool(sweeper.run_if_due)
            return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,  # explicit list; never "*" with credentials
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "Idempotency-Key"],
        expose_headers=["Content-Disposition"],
    )

    app.add_exception_handler(DomainError, domain_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(HTTPException, http_error_handler)

    app.include_router(health_router.router)
    app.include_router(api_router)

    # Uploaded avatars and resumes: random UUID names, and a session required.
    app.include_router(media.router)

    return app


app = create_app()
