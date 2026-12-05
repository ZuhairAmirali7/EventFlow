from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload, selectinload

from ..deps import DB, OptionalUser, Pager
from ..errors import not_found
from ..models import CATEGORIES, Event, TicketTier, utcnow
from ..schemas import CategoryCount, EventDetail, EventSummary, Page
from ..services.serializers import event_details, event_summaries

router = APIRouter(prefix="/api/events", tags=["events"])


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("", response_model=Page[EventSummary])
def list_events(
    request: Request,
    response: Response,
    db: DB,
    pg: Pager,
    q: str | None = Query(None, max_length=100),
    category: Literal["music", "tech", "sports", "arts", "food", "business", "comedy", "community"] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    upcoming: bool = True,
    sort: Literal["date", "price"] = "date",
):
    cache = request.app.state.event_list_cache
    key = (q, category, date_from, date_to, upcoming, sort, pg.page, pg.page_size)
    cached = cache.get(key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return cached
    conds = [Event.status == "published"]
    if upcoming:
        conds.append(Event.ends_at >= utcnow())
    if category:
        conds.append(Event.category == category)
    if date_from:
        conds.append(Event.starts_at >= datetime.combine(date_from, time.min, tzinfo=UTC))
    if date_to:
        conds.append(Event.starts_at < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=UTC))
    if q and q.strip():
        pat = f"%{_escape_like(q.strip())}%"
        conds.append(
            or_(*(c.ilike(pat, escape="\\") for c in (Event.title, Event.venue, Event.city, Event.description)))
        )
    total = db.scalar(select(func.count()).select_from(Event).where(*conds)) or 0
    stmt = select(Event).where(*conds)
    if sort == "price":
        minp = (
            select(func.min(TicketTier.price_cents)).where(TicketTier.event_id == Event.id).correlate(Event).scalar_subquery()
        )
        stmt = stmt.order_by(func.coalesce(minp, 0), Event.starts_at, Event.id)
    else:
        stmt = stmt.order_by(Event.starts_at, Event.id)
    events = db.scalars(stmt.options(joinedload(Event.organizer)).limit(pg.page_size).offset(pg.offset)).unique().all()
    sums = event_summaries(db, events)
    page = Page[EventSummary](items=[sums[e.id] for e in events], page=pg.page, page_size=pg.page_size, total=total)
    if cache.enabled:
        cache.set(key, page)
        response.headers["X-Cache"] = "MISS"
    return page


@router.get("/categories", response_model=list[CategoryCount])
def categories(db: DB):
    rows = dict(
        db.execute(
            select(Event.category, func.count()).where(Event.status == "published", Event.ends_at >= utcnow()).group_by(Event.category)
        ).all()
    )
    return [CategoryCount(category=c, count=rows.get(c, 0)) for c in CATEGORIES if rows.get(c)]


@router.get("/{id_or_slug}", response_model=EventDetail)
def event_detail(id_or_slug: str, db: DB, user: OptionalUser):
    cond = Event.id == int(id_or_slug) if id_or_slug.isdigit() and len(id_or_slug) < 10 else Event.slug == id_or_slug
    ev = db.scalars(select(Event).where(cond).options(selectinload(Event.tiers))).first()
    if ev is None:
        raise not_found("Event not found")
    if ev.status != "published" and not (user and (user.role == "admin" or ev.organizer_id == user.id)):
        raise not_found("Event not found")  # drafts are invisible to everyone but the owner/admin
    return event_details(db, [ev])[0]
