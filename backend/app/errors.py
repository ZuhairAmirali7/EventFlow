from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import TimeoutError as SATimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("eventflow")

_STATUS_CODES = {
    400: "VALIDATION_ERROR",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "VALIDATION_ERROR",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
}


class AppError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}
        self.headers = headers


def not_found(message: str = "Resource not found") -> AppError:
    return AppError(404, "NOT_FOUND", message)


def forbidden(message: str = "You do not have permission to do this") -> AppError:
    return AppError(403, "FORBIDDEN", message)


def conflict(message: str, details: dict[str, Any] | None = None) -> AppError:
    return AppError(409, "CONFLICT", message, details)


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


def error_response(status: int, code: str, message: str, details=None, headers=None) -> JSONResponse:
    return JSONResponse(error_body(code, message, details), status_code=status, headers=headers)


def _clean_errors(errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for e in errors:
        loc = [str(p) for p in e.get("loc", ()) if p not in ("body",)]
        out.append({"field": ".".join(loc), "message": str(e.get("msg", "invalid")), "type": e.get("type", "")})
    return out


def _field_map(errors: list[dict[str, Any]]) -> dict[str, str]:
    """{fieldName: message} using the last loc element; list-item errors (e.g. tiers.0.name) are skipped to avoid mislabelling."""
    out: dict[str, str] = {}
    for e in errors:
        loc = [p for p in e.get("loc", ()) if p != "body"]
        if not loc or any(isinstance(p, int) for p in loc):
            continue
        out.setdefault(str(loc[-1]), str(e.get("msg", "invalid")))
    return out


def _maybe_log_suspicious_input(request: Request, errors: list[dict[str, Any]]) -> None:
    """Log a security event only when rejected input carries attack markers (XSS/SQLi/...).
    Ordinary typos are not logged, keeping ingestion low. Values are never logged: only the
    field names, error types and the indicator categories."""
    from . import security_events as sev

    indicators = sev.suspicious_indicators([e.get("input") for e in errors])
    if not indicators:
        return
    fields = sorted({".".join(str(p) for p in e.get("loc", ()) if p != "body") for e in errors})[:10]
    sev.emit(
        request, "input.suspicious_validation_failure", outcome="blocked", severity="medium", status=422,
        indicators=indicators, fields=fields, error_types=sorted({str(e.get("type", "")) for e in errors})[:10],
    )  # fmt: skip


def install_error_handlers(app: FastAPI, spa_handler=None) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return error_response(exc.status, exc.code, exc.message, exc.details, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        _maybe_log_suspicious_input(request, exc.errors())
        return error_response(422, "VALIDATION_ERROR", "Request validation failed", {"errors": _clean_errors(exc.errors()), "fields": _field_map(exc.errors())})

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404 and spa_handler is not None:
            resp = spa_handler(request)
            if resp is not None:
                return resp
        code = _STATUS_CODES.get(exc.status_code, "INTERNAL" if exc.status_code >= 500 else "VALIDATION_ERROR")
        msg = "Resource not found" if exc.status_code == 404 else str(exc.detail)
        return error_response(exc.status_code, code, msg, headers=getattr(exc, "headers", None))

    @app.exception_handler(SATimeoutError)
    async def _pool(_: Request, exc: SATimeoutError):
        log.error("db pool timeout")
        return error_response(503, "INTERNAL", "Service temporarily busy, please retry")

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        log.error("unhandled exception: %s", type(exc).__name__, exc_info=exc)
        return error_response(500, "INTERNAL", "Internal server error")
