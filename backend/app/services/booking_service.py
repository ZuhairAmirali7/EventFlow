from __future__ import annotations

import hashlib
import json
from datetime import UTC, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..errors import AppError, forbidden, not_found
from ..models import Booking, BookingItem, CheckIn, Event, TicketTier, User, utcnow
from ..schemas import BookingCreate
from .activity import log_activity
from .inventory import MAX_TICKETS_PER_ORDER, calc_fee, generate_reference, generate_ticket_token

CANCEL_CUTOFF = timedelta(hours=24)


def compute_request_hash(data: BookingCreate) -> str:
    merged: dict[int, int] = {}
    for it in data.items:
        merged[it.tier_id] = merged.get(it.tier_id, 0) + it.quantity
    canon = {
        "event_id": data.event_id,
        "items": sorted(merged.items()),
        "simulate_payment": data.simulate_payment,
    }
    return hashlib.sha256(json.dumps(canon, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _find_by_key(db: Session, user_id: int, key: str) -> Booking | None:
    return db.scalars(
        select(Booking).where(Booking.user_id == user_id, Booking.idempotency_key == key).execution_options(populate_existing=True)
    ).first()


def load_booking(db: Session, booking_id: int) -> Booking:
    return db.scalars(select(Booking).where(Booking.id == booking_id).execution_options(populate_existing=True)).one()


def _replay(existing: Booking, req_hash: str) -> Booking:
    if existing.request_hash != req_hash:
        raise AppError(409, "CONFLICT", "Idempotency-Key was already used with a different request body")
    return existing


def _remaining(db: Session, tier_id: int) -> int:
    row = db.execute(select(TicketTier.capacity - TicketTier.sold).where(TicketTier.id == tier_id)).scalar()
    return int(row or 0)


def create_booking(db: Session, user: User, data: BookingCreate, key: str) -> tuple[Booking, bool]:
    """Returns (booking, created). created=False means an idempotent replay of an earlier request."""
    req_hash = compute_request_hash(data)
    existing = _find_by_key(db, user.id, key)
    if existing is not None:
        return _replay(existing, req_hash), False

    # ---- read-only validation (no inventory touched) ----
    event = db.get(Event, data.event_id)
    if event is None or event.status != "published":
        raise not_found("Event not found")
    now = utcnow()
    if event.starts_at <= now:
        raise AppError(409, "INVALID_STATE", "This event has already started")

    wanted: dict[int, int] = {}
    for it in data.items:
        wanted[it.tier_id] = wanted.get(it.tier_id, 0) + it.quantity
    tiers = {
        t.id: t
        for t in db.scalars(select(TicketTier).where(TicketTier.event_id == event.id, TicketTier.id.in_(list(wanted))))
    }
    missing = sorted(set(wanted) - set(tiers))
    if missing:
        raise AppError(422, "VALIDATION_ERROR", "Ticket tier does not belong to this event", {"tier_ids": missing})
    for tid, qty in wanted.items():
        if qty > tiers[tid].max_per_order:
            raise AppError(
                409, "LIMIT_EXCEEDED", f"At most {tiers[tid].max_per_order} tickets of this tier per order",
                {"tier_id": tid, "max_per_order": tiers[tid].max_per_order},
            )  # fmt: skip
    if sum(wanted.values()) > MAX_TICKETS_PER_ORDER:
        raise AppError(
            409, "LIMIT_EXCEEDED", f"At most {MAX_TICKETS_PER_ORDER} tickets per order",
            {"max_per_order": MAX_TICKETS_PER_ORDER},
        )  # fmt: skip

    # ---- simulated payment: decided BEFORE any inventory is consumed ----
    if data.simulate_payment == "fail":
        db.rollback()
        raise AppError(402, "PAYMENT_FAILED", "Simulated payment failed; no tickets were reserved")

    subtotal = sum(tiers[t].price_cents * q for t, q in wanted.items())
    fee = calc_fee(subtotal)
    event_id, event_title = event.id, event.title
    tier_prices = {t: (tiers[t].price_cents, tiers[t].name) for t in wanted}

    for _attempt in range(6):
        try:
            # Atomic conditional updates, always in ascending tier id order (no deadlocks between orders).
            for tid in sorted(wanted):
                q = wanted[tid]
                got = db.execute(
                    update(TicketTier)
                    .where(TicketTier.id == tid, TicketTier.event_id == event_id, TicketTier.sold + q <= TicketTier.capacity)
                    .values(sold=TicketTier.sold + q)
                    .returning(TicketTier.id)
                ).first()
                if got is None:
                    db.rollback()
                    raise AppError(
                        409, "SOLD_OUT", "Not enough tickets remaining for this tier",
                        {"tier_id": tid, "remaining": _remaining(db, tid)},
                    )  # fmt: skip
            booking = Booking(
                reference=generate_reference(), user_id=user.id, event_id=event_id, idempotency_key=key,
                request_hash=req_hash, status="confirmed", payment_status="simulated_paid",
                ticket_token=generate_ticket_token(), subtotal_cents=subtotal, fee_cents=fee,
                total_cents=subtotal + fee, created_at=now,
            )  # fmt: skip
            for tid in sorted(wanted):
                price, _name = tier_prices[tid]
                booking.items.append(
                    BookingItem(tier_id=tid, quantity=wanted[tid], unit_price_cents=price, subtotal_cents=price * wanted[tid])
                )
            db.add(booking)
            n = sum(wanted.values())
            log_activity(
                db, "booking.created", user, "booking", booking.reference,
                f"Booked {n} ticket{'s' if n != 1 else ''} for {event_title}", event_id=event_id,
            )  # fmt: skip
            db.commit()
            return load_booking(db, booking.id), True
        except IntegrityError:
            db.rollback()
            existing = _find_by_key(db, user.id, key)
            if existing is not None:  # lost the idempotency race: the other request's booking wins
                return _replay(existing, req_hash), False
            # otherwise a reference/token collision: retry with fresh random values
    raise AppError(500, "INTERNAL", "Could not allocate a booking reference")


def _is_privileged(user: User, event: Event) -> bool:
    return user.role == "admin" or event.organizer_id == user.id


def get_booking_for_user(db: Session, user: User, reference: str) -> Booking:
    """Owner, the event's organizer or an admin; anyone else gets 404 (existence is not leaked)."""
    b = db.scalars(select(Booking).where(Booking.reference == reference).execution_options(populate_existing=True)).first()
    if b is None or not (b.user_id == user.id or _is_privileged(user, b.event)):
        raise not_found("Booking not found")
    return b


def cancel_booking(db: Session, user: User, reference: str) -> Booking:
    b = get_booking_for_user(db, user, reference)
    if b.status == "cancelled":
        return b  # idempotent
    privileged = _is_privileged(user, b.event)
    if b.checked_in_at is not None:
        raise AppError(409, "INVALID_STATE", "A checked-in booking cannot be cancelled")
    now = utcnow()
    if not privileged and b.event.starts_at - now <= CANCEL_CUTOFF:
        raise AppError(409, "INVALID_STATE", "Bookings can only be cancelled more than 24 hours before the event starts")

    bid, items, event_id, event_title = b.id, [(i.tier_id, i.quantity) for i in b.items], b.event_id, b.event.title
    won = db.execute(
        update(Booking)
        .where(Booking.id == bid, Booking.status == "confirmed", Booking.checked_in_at.is_(None))
        .values(status="cancelled", payment_status="simulated_refunded", cancelled_at=now)
        .returning(Booking.id)
    ).first()
    if won is None:
        # Lost a race: someone else cancelled (fine, idempotent) or the ticket was just checked in.
        db.rollback()
        fresh = load_booking(db, bid)
        if fresh.status == "cancelled":
            return fresh
        raise AppError(409, "INVALID_STATE", "A checked-in booking cannot be cancelled")
    for tid, qty in sorted(items):  # inventory restored only by the request that flipped the status
        db.execute(update(TicketTier).where(TicketTier.id == tid).values(sold=TicketTier.sold - qty))
    log_activity(db, "booking.cancelled", user, "booking", reference, f"Cancelled booking for {event_title}", event_id=event_id)
    db.commit()
    return load_booking(db, bid)


def check_in(db: Session, user: User, token: str) -> Booking:
    b = db.scalars(select(Booking).where(Booking.ticket_token == token).execution_options(populate_existing=True)).first()
    if b is None:
        raise not_found("Unknown ticket")
    if not _is_privileged(user, b.event):
        raise forbidden("This ticket is for an event you do not manage")
    bid, event_id, title = b.id, b.event_id, b.event.title
    now = utcnow()
    won = db.execute(
        update(Booking)
        .where(Booking.id == bid, Booking.checked_in_at.is_(None), Booking.status == "confirmed")
        .values(checked_in_at=now, checked_in_by=user.id)
        .returning(Booking.id)
    ).first()
    if won is None:
        db.rollback()
        fresh = load_booking(db, bid)
        if fresh.status != "confirmed":
            raise AppError(409, "INVALID_STATE", "This booking is cancelled")
        raise AppError(
            409, "ALREADY_CHECKED_IN", "This ticket was already used",
            {"checked_in_at": fresh.checked_in_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if fresh.checked_in_at else None},
        )  # fmt: skip
    db.add(CheckIn(booking_id=bid, event_id=event_id, checked_in_by=user.id, created_at=now))
    log_activity(db, "booking.checked_in", user, "booking", b.reference, f"Checked in a ticket for {title}", event_id=event_id)
    db.commit()
    return load_booking(db, bid)
