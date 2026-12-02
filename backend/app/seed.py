"""Deterministic, idempotent demo data. Usage: SEED_DEMO_PASSWORD=... python -m app.seed [--reset]"""

from __future__ import annotations

import os
import random
import sys
from datetime import UTC, datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from .models import ActivityLog, Booking, BookingItem, CheckIn, Event, TicketTier, User
from .security import hash_password
from .services.inventory import calc_fee

FIRST = ["Ayesha", "Bilal", "Hira", "Usman", "Sana", "Hamza", "Maryam", "Ali", "Fatima", "Zain", "Noor", "Omar",
         "Iqra", "Saad", "Mehwish", "Talha", "Rabia", "Danish", "Amna", "Faisal"]  # fmt: skip
LAST = ["Khan", "Malik", "Sheikh", "Raza", "Ahmed", "Siddiqui", "Qureshi", "Butt", "Chaudhry", "Hussain"]

# (title, category, venue, city, days_ahead, local_hour_pkt, duration_h, organizer_key, image_n, tiers[(name, price_cents, capacity, max)], description)
# Start hours are LOCAL Pakistan time (PKT, UTC+5, no DST) and are converted to UTC for storage.
EVENTS = [
    ("Neon Nights Festival", "music", "Expo Centre Hall A", "Lahore", 14, 19, 5, "org1", 1,
     [("General Admission", 2500, 60, 6), ("VIP Lounge", 9000, 20, 4)],
     "An open-air evening of electronic and fusion music with three stages, local food stalls and a late-night headline set."),
    ("Unplugged Sessions Live", "music", "Hotel One Banquet Hall", "Karachi", 38, 20, 3, "org1", 2,
     [("Standard", 3500, 50, 6), ("Front Row", 12000, 16, 4)],
     "An intimate acoustic night with rising Pakistani artists performing reimagined folk and pop classics."),
    ("Cloud Native Pakistan Summit", "tech", "Arfa Software Technology Park", "Lahore", 25, 10, 7, "org1", 1,
     [("Early Bird", 1500, 16, 4), ("Standard", 3000, 50, 6), ("Workshop Pass", 6000, 14, 2)],
     "A one-day conference on containers, serverless and platform engineering, with hands-on workshops and a hiring fair."),
    ("AI & Data Meetup Islamabad", "tech", "NUST Convention Centre", "Islamabad", 9, 18, 3, "org1", 2,
     [("Free Entry", 0, 40, 4)],
     "Lightning talks and demos on applied machine learning, followed by networking over tea."),
    ("Lahore 10K City Run", "sports", "Gaddafi Stadium", "Lahore", 52, 7, 4, "org1", 1,
     [("10K Run", 2000, 70, 6), ("Family Fun Run", 1000, 30, 10)],
     "A city run starting and ending at the stadium with timing chips, hydration points and finisher medals."),
    ("Karachi Futsal Cup Finals", "sports", "Aga Khan Sports Ground", "Karachi", 5, 20, 3, "org1", 2,
     [("Stands", 800, 40, 8), ("Premium Seats", 2000, 12, 4)],
     "The final two matches of the city futsal championship under floodlights."),
    ("Rang Mahal Art Exhibition", "arts", "Alhamra Arts Council", "Lahore", 20, 11, 7, "org2", 1,
     [("Day Pass", 500, 60, 10), ("Guided Tour", 1800, 16, 6)],
     "Contemporary miniature painting, calligraphy and mixed media by 40 emerging artists, with curator-led tours."),
    ("Qawwali Evening at the Fort", "arts", "Lahore Fort Courtyard", "Lahore", 66, 20, 3, "org2", 2,
     [("Floor Seating", 3000, 24, 4), ("Chairs", 5000, 40, 6)],
     "A traditional qawwali night in a heritage courtyard. Floor seating is almost gone."),
    ("Street Food Carnival", "food", "Frere Hall Lawns", "Karachi", 12, 17, 5, "org2", 1,
     [("Entry", 600, 70, 10), ("Tasting Pass (10 stalls)", 2500, 24, 6)],
     "Over 60 stalls serving biryani, nihari, chaat, kebabs and desserts, with live cooking demos."),
    ("Startup Pitch Night", "business", "Ignite Hub", "Islamabad", 31, 18, 3, "org2", 1,
     [("Attendee", 1200, 40, 6), ("Investor Table", 8000, 10, 2)],
     "Ten early-stage founders pitch to a panel of angels and VCs. Networking dinner included for investor tables."),
    ("Stand-Up Comedy Showcase", "comedy", "T2F Theatre", "Karachi", 45, 20, 2, "org1", 1,
     [("General", 1500, 50, 6)],
     "Six comedians, one stage: an English and Urdu stand-up showcase of observational and satirical comedy."),
    ("Riverside Clean-up and Picnic", "community", "Ravi Riverside Park", "Faisalabad", -12, 9, 4, "org2", 1,
     [("Volunteer", 0, 40, 10)],
     "A community clean-up morning followed by a shared picnic. Thanks to everyone who joined."),
]  # fmt: skip

PKT = timezone(timedelta(hours=5))  # Pakistan Standard Time, no DST

# target sell-through per event (fraction of total capacity), so the dashboard shows a realistic spread (~10% to ~85%)
FILL = {
    "Neon Nights Festival": 0.60, "Unplugged Sessions Live": 0.72, "Cloud Native Pakistan Summit": 0.50,
    "AI & Data Meetup Islamabad": 0.35, "Lahore 10K City Run": 0.20, "Karachi Futsal Cup Finals": 0.85,
    "Rang Mahal Art Exhibition": 0.16, "Qawwali Evening at the Fort": 0.60, "Street Food Carnival": 0.45,
    "Startup Pitch Night": 0.55, "Stand-Up Comedy Showcase": 0.78, "Riverside Clean-up and Picnic": 0.40,
}  # fmt: skip


def local_start_utc(now: datetime, days: int, hour_pkt: int) -> datetime:
    """UTC instant for `hour_pkt:00` Pakistan time on the PKT calendar day `days` days from now."""
    day = (now.astimezone(PKT) + timedelta(days=days)).date()
    return datetime(day.year, day.month, day.day, hour_pkt, 0, tzinfo=PKT).astimezone(UTC)


NEAR_SOLD_OUT_TIER = ("Qawwali Evening at the Fort", "Floor Seating")


def _slug(title: str) -> str:
    import re

    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def _activity(db: Session, action, actor, etype, eid, summary, event_id, at) -> None:
    db.add(
        ActivityLog(
            action=action, actor_id=actor.id if actor else None, actor_role=actor.role if actor else None,
            entity_type=etype, entity_id=str(eid), summary=summary, event_id=event_id, created_at=at,
        )
    )  # fmt: skip


def run_seed(sm: sessionmaker[Session], password: str, reset: bool = False) -> bool:
    """Returns True if data was created, False if skipped because events already exist."""
    rng = random.Random(42)
    now = datetime.now(UTC).replace(microsecond=0)
    with sm() as db:
        if reset:
            db.execute(text("TRUNCATE activity_log, check_ins, booking_items, bookings, ticket_tiers, events, users RESTART IDENTITY CASCADE"))
            db.commit()
        elif db.scalar(select(Event.id).limit(1)) is not None:
            return False

        pw_hash = hash_password(password)  # one hash reused for all demo accounts (distinct salts not needed for demo data)
        created = now - timedelta(days=45)

        def mk_user(email, name, role):
            u = User(email=email, name=name, password_hash=pw_hash, role=role, created_at=created)
            db.add(u)
            return u

        admin = mk_user("admin@eventflow.demo", "Demo Admin", "admin")
        org1 = mk_user("organizer@eventflow.demo", "Pulse Live", "organizer")
        org2 = mk_user("organizer2@eventflow.demo", "Northside Arts", "organizer")
        demo_att = mk_user("attendee@eventflow.demo", "Demo Attendee", "attendee")
        attendees = [demo_att]
        for i in range(20):
            name = f"{FIRST[i]} {LAST[(i * 3) % len(LAST)]}"
            attendees.append(mk_user(f"{FIRST[i].lower()}.{LAST[(i * 3) % len(LAST)].lower()}{i + 1}@example.com", name, "attendee"))
        db.flush()
        orgs = {"org1": org1, "org2": org2}

        events: dict[str, Event] = {}
        tiers: dict[tuple[str, str], TicketTier] = {}
        for title, cat, venue, city, days, hour, dur, ok, img, tier_defs, desc in EVENTS:
            start = local_start_utc(now, days, hour)
            ev = Event(
                slug=_slug(title), organizer_id=orgs[ok].id, title=title, description=desc, category=cat, venue=venue, city=city,
                starts_at=start, ends_at=start + timedelta(hours=dur), image_url=f"/images/events/{cat}-{img}.svg",
                status="published", created_at=min(now - timedelta(days=40), start - timedelta(days=30)),
                updated_at=now,
            )  # fmt: skip
            for i, (tn, price, cap, mx) in enumerate(tier_defs):
                t = TicketTier(name=tn, price_cents=price, capacity=cap, sold=0, max_per_order=mx, sort_order=i)
                ev.tiers.append(t)
                tiers[(title, tn)] = t
            db.add(ev)
            events[title] = ev
        db.flush()
        for ev in events.values():
            _activity(db, "event.created", orgs["org1" if ev.organizer_id == org1.id else "org2"], "event", ev.id,
                      f"Created draft event {ev.title}", ev.id, ev.created_at)  # fmt: skip
            _activity(db, "event.published", orgs["org1" if ev.organizer_id == org1.id else "org2"], "event", ev.id,
                      f"Published event {ev.title}", ev.id, ev.created_at + timedelta(hours=1))  # fmt: skip

        used_refs: set[str] = set()
        counter = 0
        sold = {id(t): 0 for t in tiers.values()}
        bookings_made: list[Booking] = []

        def make_booking(user: User, ev: Event, picks: list[tuple[TicketTier, int]], at: datetime) -> Booking | None:
            nonlocal counter
            for t, q in picks:
                if sold[id(t)] + q > t.capacity:
                    return None
            counter += 1
            ref = generate_ref(rng, used_refs)
            subtotal = sum(t.price_cents * q for t, q in picks)
            fee = calc_fee(subtotal)
            b = Booking(
                reference=ref, user_id=user.id, event_id=ev.id, idempotency_key=f"seed-{counter:04d}-{rng.randrange(10**8):08d}",
                request_hash=f"seed{counter:04d}".ljust(64, "0"), status="confirmed", payment_status="simulated_paid",
                ticket_token=generate_ticket_token_det(rng), subtotal_cents=subtotal, fee_cents=fee, total_cents=subtotal + fee,
                created_at=at,
            )  # fmt: skip
            for t, q in picks:
                b.items.append(BookingItem(tier_id=t.id, quantity=q, unit_price_cents=t.price_cents, subtotal_cents=t.price_cents * q))
                sold[id(t)] += q
            db.add(b)
            bookings_made.append(b)
            return b

        # 1) per-tier targets: event-level fill with a little per-tier jitter; the near sold-out tier keeps exactly 3 left
        ev_so = events[NEAR_SOLD_OUT_TIER[0]]
        t_so = tiers[NEAR_SOLD_OUT_TIER]
        past_ev = events["Riverside Clean-up and Picnic"]
        targets: dict[int, int] = {}
        for title, *_ in EVENTS:
            for t in events[title].tiers:
                frac = min(0.95, max(0.05, FILL[title] + rng.uniform(-0.05, 0.05)))
                targets[id(t)] = max(1, min(t.capacity, round(t.capacity * frac)))
        targets[id(t_so)] = t_so.capacity - 3

        # 2) bookings of 1-4 tickets spread over the last 30 days until each tier hits its target
        for title, *_ in EVENTS:
            ev = events[title]
            while True:
                open_tiers = [t for t in ev.tiers if sold[id(t)] < targets[id(t)]]
                if not open_tiers:
                    break
                t = rng.choices(open_tiers, weights=[targets[id(x)] - sold[id(x)] for x in open_tiers])[0]
                q = min(rng.randint(1, min(4, t.max_per_order)), targets[id(t)] - sold[id(t)])
                user = rng.choice(attendees)
                if ev is past_ev:
                    at = now - timedelta(days=rng.randint(13, 30), hours=rng.randint(0, 23))
                else:
                    # weight toward recent days so the trend has an upward shape
                    day = int(30 * (rng.random() ** 1.6))
                    at = now - timedelta(days=day, hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
                if make_booking(user, ev, [(t, q)], at) is None:
                    targets[id(t)] = sold[id(t)]  # cannot happen (targets <= capacity); guard against looping
        db.flush()

        # 3) cancellations and check-ins
        non_so = [b for b in bookings_made if b.event_id != ev_so.id]
        cancelled = rng.sample([b for b in non_so if b.event_id != past_ev.id], 5)
        for b in cancelled:
            b.status = "cancelled"
            b.payment_status = "simulated_refunded"
            b.cancelled_at = b.created_at + timedelta(hours=rng.randint(2, 48))
            for it in b.items:
                sold[id(next(t for t in tiers.values() if t.id == it.tier_id))] -= it.quantity
        checkin_pool = [b for b in bookings_made if b.status == "confirmed" and b.event_id == past_ev.id]
        checkin_pool += rng.sample([b for b in non_so if b.status == "confirmed" and b.event_id != past_ev.id], 3)
        for b in checkin_pool[:12]:
            ev = next(e for e in events.values() if e.id == b.event_id)
            b.checked_in_at = min(now - timedelta(hours=1), ev.starts_at + timedelta(minutes=rng.randint(5, 90)))
            b.checked_in_by = ev.organizer_id
            b.checked_in_at = max(b.checked_in_at, b.created_at + timedelta(minutes=5))
            db.add(CheckIn(booking_id=b.id, event_id=ev.id, checked_in_by=ev.organizer_id, created_at=b.checked_in_at))

        by_id_user = {u.id: u for u in attendees + [admin, org1, org2]}
        by_id_event = {e.id: e for e in events.values()}
        for b in bookings_made:
            ev = by_id_event[b.event_id]
            n = sum(it.quantity for it in b.items)
            u = by_id_user[b.user_id]
            _activity(db, "booking.created", u, "booking", b.reference,
                      f"Booked {n} ticket{'s' if n != 1 else ''} for {ev.title}", ev.id, b.created_at)  # fmt: skip
            if b.status == "cancelled":
                _activity(db, "booking.cancelled", u, "booking", b.reference, f"Cancelled booking for {ev.title}", ev.id, b.cancelled_at)
            if b.checked_in_at:
                org = by_id_user[ev.organizer_id]
                _activity(db, "booking.checked_in", org, "booking", b.reference, f"Checked in a ticket for {ev.title}", ev.id, b.checked_in_at)

        # inventory counters == sum of confirmed booking items
        confirmed_qty: dict[int, int] = {}
        for b in bookings_made:
            if b.status == "confirmed":
                for it in b.items:
                    confirmed_qty[it.tier_id] = confirmed_qty.get(it.tier_id, 0) + it.quantity
        for t in tiers.values():
            t.sold = sold[id(t)]
            assert t.sold == confirmed_qty.get(t.id, 0) and 0 <= t.sold <= t.capacity, f"seed inventory mismatch for {t.name}"
        assert t_so.capacity - t_so.sold == 3, "near sold-out tier must have exactly 3 left"
        db.commit()
        return True


def generate_ref(rng: random.Random, used: set[str]) -> str:
    from .services.inventory import REF_ALPHABET

    while True:
        ref = "EF-" + "".join(rng.choice(REF_ALPHABET) for _ in range(6))
        if ref not in used:
            used.add(ref)
            return ref


def generate_ticket_token_det(rng: random.Random) -> str:
    import base64

    return base64.urlsafe_b64encode(rng.randbytes(24)).decode().rstrip("=")


def main() -> int:
    from .config import get_settings
    from .db import make_engine, make_sessionmaker

    password = os.environ.get("SEED_DEMO_PASSWORD")
    if not password:
        print("SEED_DEMO_PASSWORD is required to seed demo accounts", file=sys.stderr)  # noqa: T201
        return 1
    settings = get_settings()
    if settings.app_env == "production":
        print("Refusing to seed demo data with APP_ENV=production", file=sys.stderr)  # noqa: T201
        return 1
    engine = make_engine(settings.database_url)
    created = run_seed(make_sessionmaker(engine), password, reset="--reset" in sys.argv)
    print("seeded demo data" if created else "events already exist, skipping (use --reset to recreate)")  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
