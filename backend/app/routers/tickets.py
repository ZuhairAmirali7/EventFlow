from __future__ import annotations

import logging

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, Response

from ..errors import AppError, not_found
from ..services import tickets as svc

log = logging.getLogger("eventflow")
router = APIRouter(prefix="/api/tickets", tags=["tickets"])

_PENDING = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="refresh" content="3">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Generating your ticket</title>
<style>body{font-family:system-ui,sans-serif;background:#fdfbf7;color:#1f1b16;display:grid;place-items:center;min-height:90vh}
p{color:#5e554a}</style></head><body><main><h1>Your e-ticket is being generated</h1>
<p>An Azure Function is writing it to Blob Storage. This page refreshes every 3 seconds.</p></main></body></html>"""


@router.get("/{reference}")
def download(request: Request, reference: str, exp: int = Query(...), sig: str = Query(..., max_length=100)):
    """Short-lived signed link (issued only to the booking owner) -> proxied read of the private blob."""
    s = request.app.state.settings
    if not s.tickets_enabled:
        raise not_found("Not found")
    reference = reference.upper()
    if not svc.verify(s, reference, exp, sig):
        raise AppError(403, "FORBIDDEN", "This ticket link is invalid or has expired; open it again from your booking")
    try:
        content = svc.fetch_ticket(s, reference)
    except Exception as exc:
        log.warning("ticket fetch failed: %s", type(exc).__name__)
        raise AppError(503, "INTERNAL", "Ticket storage is temporarily unavailable") from exc
    if content is None:
        return HTMLResponse(_PENDING, status_code=202, headers={"Cache-Control": "no-store"})
    return Response(
        content,
        media_type="text/html; charset=utf-8",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'inline; filename="eventflow-ticket-{reference}.html"',
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:",
            "X-Content-Type-Options": "nosniff",
        },
    )
