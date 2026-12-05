"""Async e-tickets: enqueue a message when a booking is confirmed; serve the generated file from a
private Blob container through the managed identity (no public access, no account keys).

Storage REST API is used directly (httpx) so the image needs no Azure SDK.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import time
from typing import Any
from xml.sax.saxutils import escape

from .. import azure_identity
from ..config import Settings
from ..models import Booking

log = logging.getLogger("eventflow")

STORAGE_RESOURCE = "https://storage.azure.com/"
STORAGE_VERSION = "2023-11-03"
REFERENCE_RE = re.compile(r"^[A-Z0-9-]{4,32}$")


def blob_name(reference: str) -> str:
    return f"{reference}.html"


def ticket_message(booking: Booking) -> dict[str, Any]:
    ev = booking.event
    return {
        "schema": "eventflow.ticket.v1",
        "reference": booking.reference,
        "ticket_token": booking.ticket_token,
        "attendee": booking.user.name,
        "event": {
            "title": ev.title,
            "starts_at": ev.starts_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "venue": ev.venue,
            "city": ev.city,
        },
        "items": [{"tier": i.tier.name, "quantity": i.quantity, "subtotal_cents": i.subtotal_cents} for i in booking.items],
        "total_cents": booking.total_cents,
        "currency": "USD",
        "created_at": booking.created_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def enqueue_ticket(settings: Settings, message: dict[str, Any]) -> bool:
    """Put one message on the queue (base64, the Functions default). Never raises: the booking is
    already committed, so a queue problem must not turn into an error for the user."""
    if not settings.tickets_enabled:
        return False
    try:
        body = base64.b64encode(json.dumps(message, separators=(",", ":")).encode()).decode()
        xml = f"<QueueMessage><MessageText>{escape(body)}</MessageText></QueueMessage>"
        with azure_identity.http_client() as client:
            token = azure_identity.get_token(STORAGE_RESOURCE, client)
            r = client.post(
                f"{settings.ticket_queue_url.rstrip('/')}/messages",
                content=xml.encode(),
                headers={"Authorization": f"Bearer {token}", "x-ms-version": STORAGE_VERSION, "Content-Type": "application/xml"},
            )
            r.raise_for_status()
        log.info("ticket enqueued", extra={"route": "tickets"})
        return True
    except Exception as exc:
        log.warning("ticket enqueue failed: %s", type(exc).__name__)
        return False


def _sig(secret: str, reference: str, exp: int) -> str:
    mac = hmac.new(secret.encode(), f"ticket:{reference}:{exp}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode().rstrip("=")


def signed_url(settings: Settings, reference: str, now: float | None = None) -> str:
    exp = int((now or time.time()) + settings.ticket_link_ttl_seconds)
    return f"/api/tickets/{reference}?exp={exp}&sig={_sig(settings.jwt_secret, reference, exp)}"


def verify(settings: Settings, reference: str, exp: int, sig: str, now: float | None = None) -> bool:
    if exp < (now or time.time()) or not REFERENCE_RE.match(reference):
        return False
    return hmac.compare_digest(sig, _sig(settings.jwt_secret, reference, exp))


def fetch_ticket(settings: Settings, reference: str) -> bytes | None:
    """Ticket file bytes, or None if the Function has not written it yet."""
    with azure_identity.http_client() as client:
        token = azure_identity.get_token(STORAGE_RESOURCE, client)
        r = client.get(
            f"{settings.ticket_blob_container_url.rstrip('/')}/{blob_name(reference)}",
            headers={"Authorization": f"Bearer {token}", "x-ms-version": STORAGE_VERSION},
        )
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.content
