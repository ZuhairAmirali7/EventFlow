"""Trustworthy client IP resolution for security logging and rate limiting.

Uvicorn runs with ``--proxy-headers --forwarded-allow-ips '*'`` (needed so the scheme from Azure
Container Apps ingress is honoured). With ``*`` uvicorn takes the *leftmost* X-Forwarded-For entry,
which is supplied by the client and can be spoofed. Security decisions therefore must not use
``request.client.host``.

Instead we count ``TRUSTED_PROXY_HOPS`` entries from the *right* of X-Forwarded-For: each trusted
proxy appends the address it received the connection from, so the entry appended by the nearest
trusted proxy (Container Apps ingress = 1 hop) is the real peer. Anything to the left of it is
client-controlled and ignored.

With ``TRUSTED_PROXY_HOPS=0`` (local development, tests) forwarding headers are ignored entirely.
"""

from __future__ import annotations

import ipaddress

from starlette.types import Scope


def _valid_ip(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    # "[2001:db8::1]:443" / "1.2.3.4:5678" forms
    if value.startswith("[") and "]" in value:
        value = value[1 : value.index("]")]
    elif value.count(":") == 1:
        value = value.split(":", 1)[0]
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return None


def _xff_entries(scope: Scope) -> list[str]:
    values = [v.decode("latin-1") for k, v in scope.get("headers", []) if k == b"x-forwarded-for"]
    entries: list[str] = []
    for v in values:
        entries.extend(p.strip() for p in v.split(",") if p.strip())
    return entries


def resolve_client_ip(scope: Scope, trusted_proxy_hops: int) -> str | None:
    """Return a validated client IP string, or None when it cannot be determined reliably."""
    if trusted_proxy_hops > 0:
        entries = _xff_entries(scope)
        if len(entries) >= trusted_proxy_hops:
            return _valid_ip(entries[-trusted_proxy_hops])
        return None  # expected proxy header missing: do not guess
    client = scope.get("client")
    return _valid_ip(client[0]) if client else None
