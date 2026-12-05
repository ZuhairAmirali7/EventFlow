"""Managed identity tokens on Azure Container Apps without the Azure SDK.

Container Apps exposes IDENTITY_ENDPOINT/IDENTITY_HEADER. With a *user-assigned* identity the
request must name it with ``client_id`` (AZURE_CLIENT_ID); without it the endpoint only serves a
system-assigned identity, which this app does not have (that was the v0.3.0 azure_metrics bug).
"""

from __future__ import annotations

import os
import threading
import time
from typing import Any

_tokens: dict[str, tuple[str, float]] = {}
_lock = threading.Lock()


def available() -> bool:
    return bool(os.environ.get("IDENTITY_ENDPOINT") and os.environ.get("IDENTITY_HEADER"))


def http_client():  # indirection so tests can inject a mock transport
    import httpx

    return httpx.Client(timeout=5.0)


def token_params(resource: str) -> dict[str, str]:
    params = {"resource": resource, "api-version": "2019-08-01"}
    client_id = os.environ.get("AZURE_CLIENT_ID")
    if client_id:
        params["client_id"] = client_id
    return params


def fetch_token(client: Any, resource: str) -> tuple[str, float]:
    r = client.get(
        os.environ["IDENTITY_ENDPOINT"],
        params=token_params(resource),
        headers={"X-IDENTITY-HEADER": os.environ["IDENTITY_HEADER"]},
    )
    r.raise_for_status()
    body = r.json()
    try:
        expires = float(body.get("expires_on", 0))
    except (TypeError, ValueError):
        expires = 0.0
    return body["access_token"], expires or time.time() + 3000


def get_token(resource: str, client: Any | None = None) -> str:
    """Cached token for ``resource`` (refreshed 5 minutes before expiry)."""
    with _lock:
        cached = _tokens.get(resource)
        if cached and cached[1] - 300 > time.time():
            return cached[0]
    if client is None:
        with http_client() as c:
            tok = fetch_token(c, resource)
    else:
        tok = fetch_token(client, resource)
    with _lock:
        _tokens[resource] = tok
    return tok[0]


def clear_cache() -> None:
    with _lock:
        _tokens.clear()
