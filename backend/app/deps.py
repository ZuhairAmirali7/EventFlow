from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import security_events as sev
from .config import Settings
from .db import get_db
from .errors import AppError, forbidden
from .models import User
from .security import decode_access_token

_bearer = HTTPBearer(auto_error=False)

DB = Annotated[Session, Depends(get_db)]
Creds = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def _user_from_creds(
    creds: HTTPAuthorizationCredentials | None,
    db: Session,
    settings: Settings,
    request: Request | None = None,
) -> User:
    """Resolve the bearer token to a user. When ``request`` is given, failures are recorded as
    security events (the token itself is never logged)."""

    def fail(reason: str, message: str, event: str = "auth.token.invalid", severity: str = "low") -> AppError:
        if request is not None:
            sev.emit(request, event, outcome="failure", severity=severity, status=401, reason=reason)
        return AppError(401, "UNAUTHORIZED", message, headers={"WWW-Authenticate": "Bearer"})

    if creds is None:
        raise fail("missing_token", "Authentication required", event="authz.unauthenticated")
    try:
        payload = decode_access_token(creds.credentials, settings.jwt_secret)
    except AppError as exc:
        expired = isinstance(exc.__cause__, jwt.ExpiredSignatureError)
        raise fail("expired" if expired else "invalid_signature_or_format", exc.message) from exc
    try:
        uid = int(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise fail("bad_subject", "Invalid token", severity="medium") from exc
    user = db.get(User, uid)
    if user is None:
        raise fail("unknown_subject", "Invalid token", severity="medium")
    return user


def current_user(creds: Creds, db: DB, request: Request) -> User:
    return _user_from_creds(creds, db, request.app.state.settings, request)


def optional_user(creds: Creds, db: DB, request: Request) -> User | None:
    if creds is None:
        return None
    try:
        return _user_from_creds(creds, db, request.app.state.settings)
    except AppError:
        return None


CurrentUser = Annotated[User, Depends(current_user)]
OptionalUser = Annotated[User | None, Depends(optional_user)]


def require_organizer(user: CurrentUser, request: Request) -> User:
    if user.role not in ("organizer", "admin"):
        sev.emit(
            request, "authz.organizer_denied", outcome="denied", severity="low", status=403,
            user_id=user.id, user_role=user.role, required_role="organizer",
        )  # fmt: skip
        raise forbidden("Organizer role required")
    return user


def require_admin(user: CurrentUser, request: Request) -> User:
    if user.role != "admin":
        sev.emit(
            request, "authz.admin_denied", outcome="denied", severity="medium", status=403,
            user_id=user.id, user_role=user.role, required_role="admin",
        )  # fmt: skip
        raise forbidden("Admin role required")
    return user


Organizer = Annotated[User, Depends(require_organizer)]
Admin = Annotated[User, Depends(require_admin)]


@dataclass
class Pagination:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def pagination(page: int = Query(1, ge=1, le=100000), page_size: int = Query(20, ge=1, le=100)) -> Pagination:
    return Pagination(page, page_size)


Pager = Annotated[Pagination, Depends(pagination)]
