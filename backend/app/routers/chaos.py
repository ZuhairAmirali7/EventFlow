"""Self-healing demo: make /health/live fail for N seconds so the liveness probe restarts the container.

Off by default (CHAOS_ENABLED). The caller must send the token from Key Vault in X-Chaos-Token, so no
admin password is typed during the demo. When disabled the route answers 404 like any unknown path.
"""

from __future__ import annotations

import hmac
import logging
import time
from typing import Annotated

from fastapi import APIRouter, Header, Query, Request

from .. import security_events as sev
from ..errors import AppError, not_found

log = logging.getLogger("eventflow")
router = APIRouter(prefix="/api/chaos", tags=["chaos"], include_in_schema=False)

MAX_SECONDS = 300


def liveness_failing(app_state) -> float:
    """Seconds left in an injected liveness failure (0 when healthy)."""
    until = getattr(app_state, "chaos_until", 0.0)
    return max(0.0, until - time.monotonic())


@router.post("/liveness-failure", status_code=202)
def fail_liveness(
    request: Request,
    seconds: int = Query(60, ge=5, le=MAX_SECONDS),
    token: Annotated[str | None, Header(alias="X-Chaos-Token")] = None,
):
    s = request.app.state.settings
    if not s.chaos_active:
        raise not_found("Not found")
    if not token or not hmac.compare_digest(token.encode(), (s.chaos_token or "").encode()):
        sev.emit(request, "chaos.denied", outcome="denied", severity="medium", status=403, reason="bad_or_missing_token")
        raise AppError(403, "FORBIDDEN", "Invalid chaos token")
    request.app.state.chaos_until = time.monotonic() + seconds
    sev.emit(request, "chaos.liveness_failure", outcome="success", severity="low", status=202, seconds=seconds)
    log.warning("chaos: /health/live will return 503", extra={"replica": s.container_app_replica_name})
    return {
        "status": "liveness_failing",
        "seconds": seconds,
        "replica": s.container_app_replica_name,
        "note": "The liveness probe will fail and Azure Container Apps will restart this container.",
    }
