from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Header, Request, Response
from sqlalchemy import func, select

from ..deps import DB, CurrentUser, Pager
from ..models import Booking
from ..schemas import BookingCreate, BookingOut, Page
from ..services import booking_service as svc
from ..services import tickets
from ..services.serializers import bookings_out

router = APIRouter(prefix="/api", tags=["bookings"])


def _with_ticket_links(request: Request, out: list[BookingOut]) -> list[BookingOut]:
    """Owner views only (those carry ticket_token): add the signed e-ticket link when tickets are on."""
    s = request.app.state.settings
    if s.tickets_enabled:
        for b in out:
            if b.ticket_token and b.status == "confirmed":
                b.ticket_url = tickets.signed_url(s, b.reference)
    return out


def _view(request: Request, db, user, booking: Booking) -> BookingOut:
    owner = booking.user_id == user.id
    return _with_ticket_links(request, bookings_out(db, [booking], include_token=owner, include_attendee=not owner))[0]


@router.post("/bookings", response_model=BookingOut, status_code=201)
def create_booking(
    body: BookingCreate,
    request: Request,
    response: Response,
    background: BackgroundTasks,
    db: DB,
    user: CurrentUser,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)],
):
    booking, created = svc.create_booking(db, user, body, idempotency_key)
    response.status_code = 201 if created else 200
    settings = request.app.state.settings
    if created and settings.tickets_enabled:  # after the response is sent; never blocks or fails the booking
        background.add_task(tickets.enqueue_ticket, settings, tickets.ticket_message(booking))
    return _with_ticket_links(request, bookings_out(db, [booking], include_token=True, include_attendee=False))[0]


@router.get("/me/bookings", response_model=Page[BookingOut])
def my_bookings(request: Request, db: DB, user: CurrentUser, pg: Pager):
    total = db.scalar(select(func.count()).select_from(Booking).where(Booking.user_id == user.id)) or 0
    rows = db.scalars(
        select(Booking).where(Booking.user_id == user.id).order_by(Booking.created_at.desc(), Booking.id.desc()).limit(pg.page_size).offset(pg.offset)
    ).unique().all()
    return Page[BookingOut](
        items=_with_ticket_links(request, bookings_out(db, rows, include_token=True, include_attendee=False)),
        page=pg.page, page_size=pg.page_size, total=total,
    )


@router.get("/bookings/{reference}", response_model=BookingOut)
def get_booking(reference: str, request: Request, db: DB, user: CurrentUser):
    return _view(request, db, user, svc.get_booking_for_user(db, user, reference.upper()))


@router.post("/bookings/{reference}/cancel", response_model=BookingOut)
def cancel(reference: str, request: Request, db: DB, user: CurrentUser):
    return _view(request, db, user, svc.cancel_booking(db, user, reference.upper()))
