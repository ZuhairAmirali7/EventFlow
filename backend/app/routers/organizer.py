from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import Date, cast, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from .. import security_events as sev
from ..deps import DB, Organizer, Pager
from ..errors import AppError, conflict, not_found
from ..models import ActivityLog, Booking, BookingItem, Event, TicketTier, User, utcnow
from ..schemas import (
    ActivityOut,
    BookingOut,
    CheckInIn,
    CheckInOut,
    EventCreate,
    EventDetail,
    EventPatch,
    Page,
    TiersReplace,
)
from ..services import booking_service as svc
from ..services.activity import log_activity
from ..services.csv_export import bookings_to_csv
from ..services.serializers import bookings_out, event_details, event_summaries_with_sold

router = APIRouter(prefix="/api/organizer", tags=["organizer"])


def _slugify(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return (s or "event")[:80].strip("-")


def _unique_slug(db, title: str) -> str:
    base = _slugify(title)
    slug = base
    while db.scalar(select(Event.id).where(Event.slug == slug)) is not None:
        slug = f"{base}-{secrets.token_hex(2)}"
    return slug


def owned_event(db, user: User, event_id: int) -> Event:
    """Organizers only see their own events; a foreign event is reported as 404 (existence not leaked)."""
    ev = db.scalars(
        select(Event).where(Event.id == event_id).options(selectinload(Event.tiers)).execution_options(populate_existing=True)
    ).first()
    if ev is None or (user.role != "admin" and ev.organizer_id != user.id):
        raise not_found("Event not found")
    return ev


def _scope(user: User):
    return None if user.role == "admin" else Event.organizer_id == user.id


def _detail(db, event_id: int) -> EventDetail:
    ev = db.scalars(
        select(Event).where(Event.id == event_id).options(selectinload(Event.tiers)).execution_options(populate_existing=True)
    ).one()
    return event_details(db, [ev])[0]


# ---------------- events ----------------
@router.get("/events", response_model=Page[EventDetail])
def my_events(db: DB, user: Organizer, pg: Pager):
    cond = [c for c in (_scope(user),) if c is not None]
    total = db.scalar(select(func.count()).select_from(Event).where(*cond)) or 0
    evs = db.scalars(
        select(Event).where(*cond).options(selectinload(Event.tiers)).order_by(Event.starts_at.desc(), Event.id.desc()).limit(pg.page_size).offset(pg.offset)
    ).unique().all()
    return Page[EventDetail](items=event_details(db, evs), page=pg.page, page_size=pg.page_size, total=total)


@router.post("/events", response_model=EventDetail, status_code=201)
def create_event(body: EventCreate, db: DB, user: Organizer):
    now = utcnow()
    if body.ends_at <= body.starts_at:
        raise AppError(422, "VALIDATION_ERROR", "ends_at must be after starts_at", {"errors": [{"field": "ends_at", "message": "must be after starts_at"}]})
    if body.starts_at <= now:
        raise AppError(422, "VALIDATION_ERROR", "starts_at must be in the future", {"errors": [{"field": "starts_at", "message": "must be in the future"}]})
    ev = Event(
        slug=_unique_slug(db, body.title), organizer_id=user.id, title=body.title.strip(), description=body.description,
        category=body.category, venue=body.venue, city=body.city, starts_at=body.starts_at, ends_at=body.ends_at,
        image_url=body.image_url or f"/images/events/{body.category}-1.svg", status="draft",
    )  # fmt: skip
    for i, t in enumerate(body.tiers):
        ev.tiers.append(TicketTier(name=t.name, price_cents=t.price_cents, capacity=t.capacity, max_per_order=t.max_per_order, sort_order=i))
    db.add(ev)
    db.flush()
    log_activity(db, "event.created", user, "event", ev.id, f"Created draft event {ev.title}", event_id=ev.id)
    db.commit()
    return _detail(db, ev.id)


@router.patch("/events/{event_id}", response_model=EventDetail)
def patch_event(event_id: int, body: EventPatch, db: DB, user: Organizer):
    ev = owned_event(db, user, event_id)
    data = body.model_dump(exclude_unset=True)
    for k in ("title", "category", "venue", "city", "starts_at", "ends_at"):
        if k in data and data[k] is None:
            raise AppError(422, "VALIDATION_ERROR", f"{k} cannot be null", {"errors": [{"field": k, "message": "cannot be null"}]})
    if "starts_at" in data and data["starts_at"] != ev.starts_at and data["starts_at"] <= utcnow():
        raise AppError(422, "VALIDATION_ERROR", "starts_at must be in the future", {"errors": [{"field": "starts_at", "message": "must be in the future"}]})
    starts = data.get("starts_at", ev.starts_at)
    ends = data.get("ends_at", ev.ends_at)
    if ends <= starts:
        raise AppError(422, "VALIDATION_ERROR", "ends_at must be after starts_at", {"errors": [{"field": "ends_at", "message": "must be after starts_at"}]})
    if data.get("image_url") is None:
        data.pop("image_url", None)
    for k, v in data.items():
        setattr(ev, k, v)
    ev.updated_at = utcnow()
    log_activity(db, "event.updated", user, "event", ev.id, f"Updated event {ev.title}", event_id=ev.id)
    db.commit()
    return _detail(db, ev.id)


def _transition(db, user: User, event_id: int, target: Literal["published", "draft"], request: Request) -> EventDetail:
    ev = owned_event(db, user, event_id)
    if ev.status == "cancelled":
        raise AppError(409, "INVALID_STATE", "A cancelled event cannot change status")
    if ev.status != target:
        if target == "published" and not ev.tiers:
            raise AppError(409, "INVALID_STATE", "Add at least one ticket tier before publishing")
        ev.status = target
        ev.updated_at = utcnow()
        verb = "Published" if target == "published" else "Unpublished"
        log_activity(db, f"event.{'published' if target == 'published' else 'unpublished'}", user, "event", ev.id, f"{verb} event {ev.title}", event_id=ev.id)
        db.commit()
        sev.emit(
            request, f"privileged.event.{'publish' if target == 'published' else 'unpublish'}", outcome="success",
            severity="info", status=200, user_id=user.id, user_role=user.role, event_id=ev.id,
            on_behalf_of_other_organizer=ev.organizer_id != user.id,
        )  # fmt: skip
    return _detail(db, ev.id)


@router.post("/events/{event_id}/publish", response_model=EventDetail)
def publish(event_id: int, db: DB, user: Organizer, request: Request):
    return _transition(db, user, event_id, "published", request)


@router.post("/events/{event_id}/unpublish", response_model=EventDetail)
def unpublish(event_id: int, db: DB, user: Organizer, request: Request):
    return _transition(db, user, event_id, "draft", request)


@router.put("/events/{event_id}/tiers", response_model=EventDetail)
def replace_tiers(event_id: int, body: TiersReplace, db: DB, user: Organizer):
    ev = owned_event(db, user, event_id)
    existing = {t.id: t for t in ev.tiers}
    ids = [t.id for t in body.tiers if t.id is not None]
    if len(ids) != len(set(ids)):
        raise AppError(422, "VALIDATION_ERROR", "Duplicate tier id in request")
    unknown = sorted(set(ids) - set(existing))
    if unknown:
        raise AppError(422, "VALIDATION_ERROR", "Tier does not belong to this event", {"tier_ids": unknown})
    try:
        for tid in sorted(set(existing) - set(ids)):
            t = existing[tid]
            res = db.execute(
                TicketTier.__table__.delete().where(TicketTier.id == tid, TicketTier.sold == 0).returning(TicketTier.id)
            ).first()
            if res is None or db.scalar(select(func.count()).select_from(BookingItem).where(BookingItem.tier_id == tid)):
                raise _tier_conflict(db, tid, "Tier has sales and cannot be deleted")
        for i, t in enumerate(body.tiers):
            if t.id is None:
                db.add(TicketTier(event_id=ev.id, name=t.name, price_cents=t.price_cents, capacity=t.capacity, max_per_order=t.max_per_order, sort_order=i))
                continue
            # capacity may never drop below the number already sold (checked atomically in the UPDATE)
            res = db.execute(
                update(TicketTier)
                .where(TicketTier.id == t.id, TicketTier.sold <= t.capacity)
                .values(name=t.name, price_cents=t.price_cents, capacity=t.capacity, max_per_order=t.max_per_order, sort_order=i)
                .returning(TicketTier.id)
            ).first()
            if res is None:
                raise _tier_conflict(db, t.id, "Capacity cannot be lower than tickets already sold")
        log_activity(db, "event.tiers_updated", user, "event", ev.id, f"Updated ticket tiers for {ev.title}", event_id=ev.id)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Tier is referenced by existing bookings and cannot be deleted") from exc
    except AppError:
        db.rollback()
        raise
    return _detail(db, ev.id)


def _tier_conflict(db, tier_id: int, msg: str) -> AppError:
    sold = db.scalar(select(TicketTier.sold).where(TicketTier.id == tier_id))
    return AppError(409, "CONFLICT", msg, {"tier_id": tier_id, "sold": sold})


# ---------------- dashboard ----------------
@router.get("/dashboard")
def dashboard(db: DB, user: Organizer, days: int = Query(30)):
    if days not in (7, 30, 90):
        raise AppError(422, "VALIDATION_ERROR", "days must be one of 7, 30, 90", {"errors": [{"field": "days", "message": "must be 7, 30 or 90"}]})
    scope = _scope(user)
    ev_cond = [scope] if scope is not None else []
    now = utcnow()
    n_events, n_published = db.execute(
        select(func.count(), func.count().filter(Event.status == "published")).select_from(Event).where(*ev_cond)
    ).one()
    cap, sold, sold_pub = db.execute(
        select(
            func.coalesce(func.sum(TicketTier.capacity).filter(Event.status == "published"), 0),
            func.coalesce(func.sum(TicketTier.sold), 0),
            func.coalesce(func.sum(TicketTier.sold).filter(Event.status == "published"), 0),
        )
        .select_from(TicketTier).join(Event, Event.id == TicketTier.event_id).where(*ev_cond)
    ).one()  # fmt: skip
    n_book, revenue, checked = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(Booking.total_cents), 0),
            func.count().filter(Booking.checked_in_at.is_not(None)),
        )
        .select_from(Booking).join(Event, Event.id == Booking.event_id)
        .where(Booking.status == "confirmed", *ev_cond)
    ).one()  # fmt: skip

    start_day = (now - timedelta(days=days - 1)).date()
    since = datetime.combine(start_day, datetime.min.time(), tzinfo=UTC)
    day = cast(func.timezone("UTC", Booking.created_at), Date)
    per_day = {
        d: (b, r)
        for d, b, r in db.execute(
            select(day, func.count(), func.coalesce(func.sum(Booking.total_cents), 0))
            .select_from(Booking).join(Event, Event.id == Booking.event_id)
            .where(Booking.status == "confirmed", Booking.created_at >= since, *ev_cond).group_by(day)
        ).all()
    }  # fmt: skip
    tickets_per_day = dict(
        db.execute(
            select(day, func.sum(BookingItem.quantity))
            .select_from(BookingItem).join(Booking, Booking.id == BookingItem.booking_id).join(Event, Event.id == Booking.event_id)
            .where(Booking.status == "confirmed", Booking.created_at >= since, *ev_cond).group_by(day)
        ).all()
    )  # fmt: skip
    trend = []
    for i in range(days):
        d = start_day + timedelta(days=i)
        b, r = per_day.get(d, (0, 0))
        trend.append({"date": d.isoformat(), "bookings": b, "tickets": int(tickets_per_day.get(d, 0)), "revenue_cents": int(r)})

    upcoming = db.scalars(
        select(Event).where(Event.status == "published", Event.starts_at >= now, *ev_cond).order_by(Event.starts_at).limit(5)
    ).unique().all()
    act_cond = [] if scope is None else [ActivityLog.event_id.in_(select(Event.id).where(scope))]
    acts = db.scalars(select(ActivityLog).where(*act_cond).order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).limit(10)).all()
    return {
        "totals": {
            "events": n_events, "published": n_published, "bookings": n_book, "tickets_sold": int(sold),
            "revenue_cents": int(revenue), "sell_through_pct": round(100 * sold_pub / cap, 1) if cap else 0.0,
            "checked_in": checked,
        },
        "trend": trend,
        "upcoming": [e.model_dump(mode="json") for e in event_summaries_with_sold(db, upcoming)],
        "recent_activity": [ActivityOut.model_validate(a, from_attributes=True).model_dump(mode="json") for a in acts],
        "revenue_is_simulated": True,
    }  # fmt: skip


# ---------------- bookings / reports ----------------
def _booking_filters(user: User, q: str | None, event_id: int | None, status: str | None):
    conds = []
    if (s := _scope(user)) is not None:
        conds.append(s)
    if event_id is not None:
        conds.append(Booking.event_id == event_id)
    if status:
        conds.append(Booking.status == status)
    if q and q.strip():
        pat = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        conds.append(or_(Booking.reference.ilike(pat, escape="\\"), User.name.ilike(pat, escape="\\"), User.email.ilike(pat, escape="\\")))
    return conds


def _booking_base(stmt):
    return stmt.select_from(Booking).join(User, User.id == Booking.user_id).join(Event, Event.id == Booking.event_id)


@router.get("/bookings", response_model=Page[BookingOut])
def organizer_bookings(
    db: DB, user: Organizer, pg: Pager,
    q: str | None = Query(None, max_length=100), event_id: int | None = None,
    status: Literal["confirmed", "cancelled"] | None = None,
):  # fmt: skip
    conds = _booking_filters(user, q, event_id, status)
    total = db.scalar(_booking_base(select(func.count())).where(*conds)) or 0
    ids = db.scalars(
        _booking_base(select(Booking.id)).where(*conds).order_by(Booking.created_at.desc(), Booking.id.desc()).limit(pg.page_size).offset(pg.offset)
    ).all()
    rows = {b.id: b for b in db.scalars(select(Booking).where(Booking.id.in_(ids))).unique()} if ids else {}
    ordered = [rows[i] for i in ids if i in rows]
    return Page[BookingOut](
        items=bookings_out(db, ordered, include_token=False, include_attendee=True), page=pg.page, page_size=pg.page_size, total=total
    )


@router.get("/reports.csv")
def reports_csv(
    request: Request, db: DB, user: Organizer,
    q: str | None = Query(None, max_length=100), event_id: int | None = None,
    status: Literal["confirmed", "cancelled"] | None = None,
):  # fmt: skip
    conds = _booking_filters(user, q, event_id, status)
    ids = db.scalars(_booking_base(select(Booking.id)).where(*conds).order_by(Booking.created_at.desc(), Booking.id.desc()).limit(10000)).all()
    rows = {b.id: b for b in db.scalars(select(Booking).where(Booking.id.in_(ids))).unique()} if ids else {}
    body = bookings_to_csv([rows[i] for i in ids if i in rows])
    fname = f"eventflow-bookings-{utcnow():%Y%m%d}.csv"
    sev.emit(
        request, "privileged.data_export", outcome="success", severity="info", status=200,
        user_id=user.id, user_role=user.role, export="bookings_csv", row_count=len(ids), event_id=event_id,
    )  # fmt: skip
    return Response(
        body, media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"', "Cache-Control": "no-store"},
    )  # fmt: skip


@router.post("/check-in", response_model=CheckInOut)
def check_in(body: CheckInIn, db: DB, user: Organizer):
    b = svc.check_in(db, user, body.token.strip())
    return CheckInOut(booking=bookings_out(db, [b], include_token=False, include_attendee=True)[0])


@router.get("/activity", response_model=Page[ActivityOut])
def activity(db: DB, user: Organizer, pg: Pager):
    cond = [] if user.role == "admin" else [ActivityLog.event_id.in_(select(Event.id).where(Event.organizer_id == user.id))]
    total = db.scalar(select(func.count()).select_from(ActivityLog).where(*cond)) or 0
    rows = db.scalars(select(ActivityLog).where(*cond).order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).limit(pg.page_size).offset(pg.offset)).all()
    return Page[ActivityOut](items=[ActivityOut.model_validate(r, from_attributes=True) for r in rows], page=pg.page, page_size=pg.page_size, total=total)
