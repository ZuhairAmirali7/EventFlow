"""Structured security event logging (SIEM telemetry).

Every security event is one JSON line on stdout, written through the existing ``eventflow``
logger, so Azure Container Apps ships it to Log Analytics (table ``ContainerAppConsoleLogs_CL``,
column ``Log_s``) with no extra agent. Microsoft Sentinel analytics rules parse these lines.

Fixed envelope (see docs/security/SECURITY_LOGGING.md):
    msg="security_event", log_type="security", schema="eventflow.security/1",
    event_type, outcome, severity, request_id, source_ip, user_id, user_role,
    endpoint (route template, never the raw path), method, status,
    revision, replica, environment, ctx (small dict of non-sensitive context)

Never logged: passwords, tokens/JWT contents, Authorization or Cookie headers, connection
strings, payment data, raw request bodies, email addresses (a keyed pseudonym is used instead).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import threading
import time
from collections import deque
from typing import Any

from fastapi import Request

from .client_ip import resolve_client_ip

log = logging.getLogger("eventflow")

SCHEMA = "eventflow.security/1"

# Allowed values (kept small so KQL rules can rely on them).
SEVERITIES = ("info", "low", "medium", "high")
OUTCOMES = ("success", "failure", "denied", "blocked", "detected")

# Keys that must never appear in ctx, whatever a caller passes.
_FORBIDDEN_CTX_KEYS = {
    "password", "new_password", "token", "access_token", "refresh_token", "authorization", "cookie",
    "jwt", "secret", "database_url", "connection_string", "card", "card_number", "cvv", "email", "body",
}  # fmt: skip
_MAX_CTX_STR = 120


def _clean_ctx(ctx: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in ctx.items():
        if k.lower() in _FORBIDDEN_CTX_KEYS or v is None:
            continue
        if isinstance(v, bool | int | float):
            out[k] = v
        elif isinstance(v, list | tuple):
            out[k] = [str(i)[:_MAX_CTX_STR] for i in list(v)[:10]]
        else:
            out[k] = str(v)[:_MAX_CTX_STR]
    return out


def account_pseudonym(email: str, secret: str) -> str:
    """Stable, non-reversible identifier for a login target (lets rules group attempts per
    account without storing the email). Keyed with a key derived from the app secret so it
    cannot be brute-forced from a list of known emails without that secret."""
    key = hashlib.sha256(b"eventflow-security-log|" + secret.encode()).digest()
    return hmac.new(key, email.strip().lower().encode(), hashlib.sha256).hexdigest()[:16]


def request_context(request: Request) -> dict[str, Any]:
    st = request.app.state.settings
    scope = request.scope
    route = scope.get("route")
    return {
        "request_id": getattr(request.state, "request_id", None),
        "source_ip": resolve_client_ip(scope, st.trusted_proxy_hops),
        "endpoint": getattr(route, "path", None) or "unmatched",
        "method": scope.get("method"),
        "revision": st.container_app_revision,
        "replica": st.container_app_replica_name,
        "environment": st.app_env,
    }


def emit(
    request: Request,
    event_type: str,
    *,
    outcome: str,
    severity: str,
    status: int,
    user_id: int | None = None,
    user_role: str | None = None,
    **ctx: Any,
) -> dict[str, Any]:
    """Write one security event. Never raises (logging must not break the request)."""
    try:
        if severity not in SEVERITIES:
            severity = "medium"
        if outcome not in OUTCOMES:
            outcome = "failure"
        sec: dict[str, Any] = {
            "log_type": "security",
            "schema": SCHEMA,
            "event_type": event_type,
            "outcome": outcome,
            "severity": severity,
            **request_context(request),
            "status": status,
            "user_id": user_id,
            "user_role": user_role,
            "ctx": _clean_ctx(ctx),
        }
        level = logging.WARNING if severity in ("medium", "high") else logging.INFO
        log.log(level, "security_event", extra={"sec": sec})
        return sec
    except Exception:  # pragma: no cover - defensive
        log.warning("security_event emit failed")
        return {}


class FailureCounter:
    """Sliding-window counter of failed logins per source (instance-local, bounded memory).

    Used only to emit an application-side ``auth.login.repeated_failure`` signal. Cross-replica
    correlation is done centrally by the Sentinel analytics rule, which sees all replicas."""

    def __init__(self, threshold: int = 5, window_seconds: float = 300, max_keys: int = 10000):
        self.threshold = threshold
        self.window = window_seconds
        self.max_keys = max_keys
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def add(self, key: str) -> int:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > self.max_keys:
                for k in [k for k, q in self._hits.items() if not q or now - q[-1] >= self.window]:
                    del self._hits[k]
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] >= self.window:
                q.popleft()
            q.append(now)
            return len(q)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


login_failures = FailureCounter(threshold=5, window_seconds=300)


# --------------------------------------------------------------- suspicious input detection
# Markers that ordinary users of an event-booking form do not type. Only the *category* is
# logged, never the value itself.
_INDICATORS: dict[str, tuple[str, ...]] = {
    "xss": ("<script", "javascript:", "onerror=", "onload=", "<iframe", "<svg"),
    "sqli": ("' or ", "'or'", "union select", "; drop ", "--'", "' --", "sleep(", "1=1"),
    "path_traversal": ("../", "..\\", "%2e%2e"),
    "template_injection": ("${jndi", "{{", "<%="),
    "null_byte": ("\x00", "%00"),
}


def suspicious_indicators(values: list[Any]) -> list[str]:
    found: set[str] = set()
    for v in values:
        if not isinstance(v, str):
            continue
        low = v.lower()[:2000]
        for name, markers in _INDICATORS.items():
            if any(m in low for m in markers):
                found.add(name)
    return sorted(found)
