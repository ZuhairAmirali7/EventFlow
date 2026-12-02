from __future__ import annotations

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .. import security_events as sev
from ..client_ip import resolve_client_ip
from ..deps import DB, CurrentUser
from ..errors import AppError
from ..models import User
from ..schemas import LoginIn, RegisterIn, TokenOut, UserOut
from ..security import create_access_token, hash_password, login_limiter, verify_password
from ..services.activity import log_activity

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _token(user: User, request: Request) -> TokenOut:
    s = request.app.state.settings
    return TokenOut(
        access_token=create_access_token(user.id, user.role, s.jwt_secret, s.jwt_ttl_seconds),
        expires_in=s.jwt_ttl_seconds,
        user=UserOut.model_validate(user),
    )


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: DB, request: Request):
    if db.scalar(select(User.id).where(User.email == body.email)) is not None:
        raise AppError(409, "CONFLICT", "An account with this email already exists")
    user = User(email=body.email, name=body.name, password_hash=hash_password(body.password), role="attendee")
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "CONFLICT", "An account with this email already exists") from exc
    log_activity(db, "user.registered", user, "user", user.id, "New attendee account registered")
    db.commit()
    sev.emit(
        request,
        "auth.register.success",
        outcome="success",
        severity="info",
        status=201,
        user_id=user.id,
        user_role=user.role,
    )
    return _token(user, request)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: DB, request: Request):
    settings = request.app.state.settings
    # Trusted source IP (never the client-supplied leftmost X-Forwarded-For entry).
    ip = resolve_client_ip(request.scope, settings.trusted_proxy_hops) or "unknown"
    target = sev.account_pseudonym(body.email, settings.jwt_secret)
    allowed, retry = login_limiter.hit(f"{ip}|{body.email}")
    if not allowed:
        sev.emit(
            request, "auth.rate_limited", outcome="blocked", severity="medium", status=429,
            target_account=target, retry_after_seconds=int(retry), limiter="login_10_per_60s",
        )  # fmt: skip
        raise AppError(
            429, "RATE_LIMITED", "Too many login attempts, try again later",
            {"retry_after_seconds": int(retry)}, headers={"Retry-After": str(int(retry))},
        )  # fmt: skip
    user = db.scalar(select(User).where(User.email == body.email))
    ok = verify_password(body.password, user.password_hash if user else None)
    if not ok or user is None:
        sev.emit(
            request, "auth.login.failure", outcome="failure", severity="low", status=401,
            user_id=user.id if user else None, user_role=user.role if user else None,
            reason="invalid_credentials", account_exists=user is not None, target_account=target,
        )  # fmt: skip
        count = sev.login_failures.add(ip)
        if count == sev.login_failures.threshold:
            sev.emit(
                request, "auth.login.repeated_failure", outcome="detected", severity="high", status=401,
                failure_count=count, window_seconds=int(sev.login_failures.window), target_account=target,
                scope="single_replica",
            )  # fmt: skip
        raise AppError(401, "UNAUTHORIZED", "Invalid email or password")
    sev.emit(
        request, "auth.login.success", outcome="success", severity="info", status=200,
        user_id=user.id, user_role=user.role,
    )  # fmt: skip
    return _token(user, request)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user
