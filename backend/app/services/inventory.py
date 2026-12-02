from __future__ import annotations

import re
import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Event, TicketTier

REF_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
REF_RE = re.compile(r"^EF-[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{6}$")
FEE_PERCENT = 5
MAX_TICKETS_PER_ORDER = 10


def calc_fee(subtotal_cents: int) -> int:
    """5% simulated service fee, rounded half-up, in integer arithmetic."""
    return (subtotal_cents * FEE_PERCENT + 50) // 100


def generate_reference() -> str:
    return "EF-" + "".join(secrets.choice(REF_ALPHABET) for _ in range(6))


def generate_ticket_token() -> str:
    return secrets.token_urlsafe(24)


def aggregates(db: Session, event_ids: list[int]) -> dict[int, dict]:
    """min price / remaining / capacity / sold per event, computed from ticket tiers."""
    if not event_ids:
        return {}
    rows = db.execute(
        select(
            TicketTier.event_id,
            func.min(TicketTier.price_cents),
            func.coalesce(func.sum(TicketTier.capacity - TicketTier.sold), 0),
            func.coalesce(func.sum(TicketTier.capacity), 0),
            func.coalesce(func.sum(TicketTier.sold), 0),
        )
        .where(TicketTier.event_id.in_(event_ids))
        .group_by(TicketTier.event_id)
    ).all()
    out = {eid: {"min_price": mp, "remaining": int(rem), "capacity": int(cap), "sold": int(sold)} for eid, mp, rem, cap, sold in rows}
    for eid in event_ids:
        out.setdefault(eid, {"min_price": None, "remaining": 0, "capacity": 0, "sold": 0})
    return out


def organizer_event_ids(db: Session, user_id: int):
    return select(Event.id).where(Event.organizer_id == user_id)
