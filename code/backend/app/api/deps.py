from typing import Annotated

from fastapi import Depends, Header, Request, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AdminOnly, NotAuthenticated
from app.db.session import get_db
from app.models.user import User, UserRole
from app.services import auth_service

DbSession = Annotated[Session, Depends(get_db)]


def get_session_token(request: Request) -> str | None:
    return request.cookies.get(settings.session_cookie_name)


def get_current_user(request: Request, db: DbSession) -> User:
    """The single authentication gate. Routes require auth by declaring
    `CurrentUser`; no route ever checks the cookie itself."""
    user = auth_service.user_for_token(db, get_session_token(request))
    if user is None:
        raise NotAuthenticated()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_admin_user(user: CurrentUser) -> User:
    if user.role is not UserRole.ADMIN:
        raise AdminOnly()
    return user


AdminUser = Annotated[User, Depends(get_admin_user)]

# Client-chosen key that makes a money-moving request safe to retry (FR-7.5).
_IDEMPOTENCY_HEADER = Header(alias="Idempotency-Key", min_length=1, max_length=255)
IdempotencyKey = Annotated[str | None, _IDEMPOTENCY_HEADER]
RequiredIdempotencyKey = Annotated[str, _IDEMPOTENCY_HEADER]


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_ttl_minutes * 60,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        path="/",
    )
