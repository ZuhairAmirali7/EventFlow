from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session

from ..models import Booking, Event, TicketTier, User
from ..schemas import (
    AttendeeOut,
    BookingItemOut,
    BookingOut,
    EventDetail,
    EventSummary,
    EventSummaryWithSold,
    OrganizerOut,
    TierOut,
)
from .inventory import aggregates


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}"


def tier_out(t: TicketTier) -> TierOut:
    return TierOut(
        id=t.id, name=t.name, price_cents=t.price_cents, capacity=t.capacity, sold=t.sold,
        remaining=t.capacity - t.sold, max_per_order=t.max_per_order, sort_order=t.sort_order,
    )  # fmt: skip


def _summary_fields(e: Event, agg: dict) -> dict:
    return dict(
        id=e.id, slug=e.slug, title=e.title, category=e.category, venue=e.venue, city=e.city,
        starts_at=e.starts_at, ends_at=e.ends_at, image_url=e.image_url, status=e.status,
        min_price_cents=agg["min_price"], remaining=agg["remaining"], capacity=agg["capacity"],
    )  # fmt: skip


def event_summaries(db: Session, events: Iterable[Event]) -> dict[int, EventSummary]:
    events = list(events)
    aggs = aggregates(db, [e.id for e in events])
    return {e.id: EventSummary(**_summary_fields(e, aggs[e.id])) for e in events}


def event_summaries_with_sold(db: Session, events: Iterable[Event]) -> list[EventSummaryWithSold]:
    events = list(events)
    aggs = aggregates(db, [e.id for e in events])
    return [EventSummaryWithSold(**_summary_fields(e, aggs[e.id]), sold=aggs[e.id]["sold"]) for e in events]


def event_details(db: Session, events: Iterable[Event]) -> list[EventDetail]:
    events = list(events)
    aggs = aggregates(db, [e.id for e in events])
    return [
        EventDetail(
            **_summary_fields(e, aggs[e.id]),
            description=e.description,
            organizer=OrganizerOut(id=e.organizer.id, name=e.organizer.name),
            tiers=[tier_out(t) for t in e.tiers],
        )
        for e in events
    ]


def bookings_out(
    db: Session, bookings: Iterable[Booking], *, include_token: bool, include_attendee: bool
) -> list[BookingOut]:
    bookings = list(bookings)
    summaries = event_summaries(db, {b.event_id: b.event for b in bookings}.values())
    out = []
    for b in bookings:
        u: User = b.user
        out.append(
            BookingOut(
                id=b.id, reference=b.reference, status=b.status, payment_status=b.payment_status,
                event=summaries[b.event_id],
                items=[
                    BookingItemOut(
                        tier_id=i.tier_id, tier_name=i.tier.name, quantity=i.quantity,
                        unit_price_cents=i.unit_price_cents, subtotal_cents=i.subtotal_cents,
                    )
                    for i in b.items
                ],
                subtotal_cents=b.subtotal_cents, fee_cents=b.fee_cents, total_cents=b.total_cents,
                ticket_token=b.ticket_token if include_token else None,
                checked_in_at=b.checked_in_at, created_at=b.created_at, cancelled_at=b.cancelled_at,
                attendee=AttendeeOut(id=u.id, name=u.name, email=mask_email(u.email)) if include_attendee else None,
            )
        )  # fmt: skip
    return out
