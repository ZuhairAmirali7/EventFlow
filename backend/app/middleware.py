from __future__ import annotations

import logging
import re
import time
import uuid
from urllib.parse import urlsplit

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .errors import error_body
from .metrics import Metrics

log = logging.getLogger("eventflow")
_SAFE_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")

CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
)
DOCS_CSP = (
    "default-src 'self'; img-src 'self' data: https://fastapi.tiangolo.com https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "connect-src 'self'; frame-ancestors 'none'"
)


def build_csp(upload_container_url: str | None) -> str:
    """The browser PUTs uploads straight to Blob Storage, so connect-src must allow that origin."""
    u = urlsplit(upload_container_url or "")
    if u.scheme != "https" or not u.netloc:
        return CSP
    return CSP.replace("connect-src 'self';", f"connect-src 'self' https://{u.netloc};")


PERMISSIONS_POLICY = "camera=(self), microphone=(), geolocation=(), payment=(), usb=()"


def _json_500(request_id: str) -> bytes:
    import json

    return json.dumps(error_body("INTERNAL", "Internal server error")).encode()


class ObservabilityMiddleware:
    """Request ID, security headers, metrics and structured access log (pure ASGI, no body buffering)."""

    def __init__(self, app: ASGIApp, metrics: Metrics, hsts: bool, revision: str, replica: str, upload_container_url: str | None = None):
        self.app = app
        self.csp = build_csp(upload_container_url)
        self.metrics = metrics
        self.hsts = hsts
        self.revision = revision
        self.replica = replica

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = None
        for k, v in scope["headers"]:
            if k == b"x-request-id":
                incoming = v.decode("latin-1")
                break
        request_id = incoming if incoming and _SAFE_ID.match(incoming) else str(uuid.uuid4())
        scope.setdefault("state", {})["request_id"] = request_id  # read by security events
        started = time.perf_counter()
        state = {"status": 500, "started": False}
        docs = scope.get("path") == "/api/docs"

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                state["status"] = message["status"]
                state["started"] = True
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
                headers["Content-Security-Policy"] = DOCS_CSP if docs else self.csp
                headers["Permissions-Policy"] = PERMISSIONS_POLICY
                if self.hsts:
                    headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            log.error(
                "unhandled exception: %s", type(exc).__name__, exc_info=exc, extra={"request_id": request_id}
            )
            if not state["started"]:
                state["status"] = 500
                body = _json_500(request_id)
                await send_wrapper(
                    {
                        "type": "http.response.start",
                        "status": 500,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()),
                        ],
                    }
                )
                await send_wrapper({"type": "http.response.body", "body": body})
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            route = scope.get("route")
            template = getattr(route, "path", None) or "unmatched"
            self.metrics.record(state["status"], duration_ms)
            level = logging.ERROR if state["status"] >= 500 else logging.INFO
            log.log(
                level,
                "request",
                extra={
                    "request_id": request_id,
                    "method": scope["method"],
                    "route": template,
                    "status": state["status"],
                    "duration_ms": duration_ms,
                    "revision": self.revision,
                    "replica": self.replica,
                },
            )
