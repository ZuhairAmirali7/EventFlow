from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PlainSerializer, field_validator

Category = Literal["music", "tech", "sports", "arts", "food", "business", "comedy", "community"]
EventStatus = Literal["draft", "published", "cancelled"]


def _to_utc(v: datetime) -> datetime:
    return v.replace(tzinfo=UTC) if v.tzinfo is None else v.astimezone(UTC)


def _ser(v: datetime) -> str:
    return v.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


UtcIn = Annotated[datetime, AfterValidator(_to_utc)]
UtcOut = Annotated[datetime, PlainSerializer(_ser, return_type=str)]

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-']+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+$")


def _check_email(v: str) -> str:
    v = v.strip().lower()
    if len(v) > 254 or not _EMAIL_RE.match(v):
        raise ValueError("invalid email address")
    return v


Email = Annotated[str, AfterValidator(_check_email)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth ----------
class RegisterIn(BaseModel):
    email: Email
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be blank")
        return v


class LoginIn(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)


class UserOut(Out):
    id: int
    email: str
    name: str
    role: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int = 3600
    user: UserOut


# ---------- events ----------
class TierOut(BaseModel):
    id: int
    name: str
    price_cents: int
    capacity: int
    sold: int
    remaining: int
    max_per_order: int
    sort_order: int


class EventSummary(BaseModel):
    id: int
    slug: str
    title: str
    category: str
    venue: str
    city: str
    starts_at: UtcOut
    ends_at: UtcOut
    image_url: str
    status: str
    min_price_cents: int | None
    currency: str = "USD"
    remaining: int
    capacity: int


class EventSummaryWithSold(EventSummary):
    sold: int


class OrganizerOut(BaseModel):
    id: int
    name: str


class EventDetail(EventSummary):
    description: str
    organizer: OrganizerOut
    tiers: list[TierOut]


class CategoryCount(BaseModel):
    category: str
    count: int


def _check_image(v: str | None) -> str | None:
    if v is None:
        return v
    if not (v.startswith("/") and not v.startswith("//")) and not v.startswith("https://"):
        raise ValueError("image_url must be a same-origin path or an https URL")
    return v


ImageUrl = Annotated[str | None, AfterValidator(_check_image), Field(max_length=500)]


class TierIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    price_cents: int = Field(ge=0, le=1_000_000)
    capacity: int = Field(ge=1, le=100_000)
    max_per_order: int = Field(default=6, ge=1, le=10)


class TierUpsert(TierIn):
    id: int | None = None


class EventCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=5000)
    category: Category
    venue: str = Field(min_length=1, max_length=200)
    city: str = Field(min_length=1, max_length=100)
    starts_at: UtcIn
    ends_at: UtcIn
    image_url: ImageUrl = None
    tiers: list[TierIn] = Field(min_length=1, max_length=10)


class EventPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    category: Category | None = None
    venue: str | None = Field(default=None, min_length=1, max_length=200)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    starts_at: UtcIn | None = None
    ends_at: UtcIn | None = None
    image_url: ImageUrl = None


class TiersReplace(BaseModel):
    tiers: list[TierUpsert] = Field(min_length=1, max_length=10)


# ---------- bookings ----------
class BookingItemIn(BaseModel):
    tier_id: int
    quantity: int = Field(ge=1, le=10)


class BookingCreate(BaseModel):
    event_id: int
    items: list[BookingItemIn] = Field(min_length=1, max_length=10)
    simulate_payment: Literal["success", "fail"] = "success"


class BookingItemOut(BaseModel):
    tier_id: int
    tier_name: str
    quantity: int
    unit_price_cents: int
    subtotal_cents: int


class AttendeeOut(BaseModel):
    id: int
    name: str
    email: str


class BookingOut(BaseModel):
    id: int
    reference: str
    status: str
    payment_status: str
    event: EventSummary
    items: list[BookingItemOut]
    subtotal_cents: int
    fee_cents: int
    total_cents: int
    currency: str = "USD"
    ticket_token: str | None = None
    ticket_url: str | None = None  # short-lived signed e-ticket link (owner only, when async tickets are on)
    checked_in_at: UtcOut | None
    created_at: UtcOut
    cancelled_at: UtcOut | None
    attendee: AttendeeOut | None = None


class CheckInIn(BaseModel):
    token: str = Field(min_length=8, max_length=128)


class CheckInOut(BaseModel):
    result: Literal["checked_in"] = "checked_in"
    booking: BookingOut


class ActivityOut(BaseModel):
    id: int
    action: str
    actor_id: int | None
    actor_role: str | None
    entity_type: str
    entity_id: str
    summary: str
    created_at: UtcOut


class Page[T](BaseModel):
    items: list[T]
    page: int
    page_size: int
    total: int
