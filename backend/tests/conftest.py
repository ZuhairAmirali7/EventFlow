from __future__ import annotations

import os

os.environ.update(
    APP_ENV="test",
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://eventflow:eventflow@localhost:5432/eventflow_test"),
    JWT_SECRET="test-secret-test-secret-test-secret-0123456789",
    LOG_LEVEL="WARNING",
    STATIC_DIR="/nonexistent-static-dir",
    RUN_MIGRATIONS_ON_START="false",
    SEED_ON_START="false",
)
os.environ.pop("AZURE_METRICS_RESOURCE_ID", None)

from datetime import timedelta  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.migrate import alembic_config  # noqa: E402
from app.models import Event, TicketTier, User, utcnow  # noqa: E402
from app.security import create_access_token, hash_password, login_limiter  # noqa: E402
from app.security_events import login_failures  # noqa: E402

PASSWORD = "Passw0rd!test"
_HASH = hash_password(PASSWORD)


@pytest.fixture(scope="session")
def app():
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    return create_app(get_settings())


@pytest.fixture(autouse=True)
def _clean(app):
    with app.state.engine.begin() as c:
        c.execute(text("TRUNCATE activity_log, check_ins, booking_items, bookings, ticket_tiers, events, users RESTART IDENTITY CASCADE"))
    login_limiter.clear()
    login_failures.clear()
    yield


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def db(app):
    with app.state.sessionmaker() as s:
        yield s


class Factory:
    def __init__(self, app, db):
        self.app, self.db = app, db
        self.n = 0

    def user(self, role="attendee", email=None, name=None) -> User:
        self.n += 1
        u = User(email=email or f"{role}{self.n}@example.com", name=name or f"{role.title()} {self.n}", password_hash=_HASH, role=role)
        self.db.add(u)
        self.db.commit()
        return u

    def headers(self, user: User) -> dict:
        s = get_settings()
        return {"Authorization": f"Bearer {create_access_token(user.id, user.role, s.jwt_secret)}"}

    def event(self, organizer: User, *, tiers=((2500, 100, 6),), status="published", days=10, title=None, category="music") -> Event:
        self.n += 1
        start = utcnow() + timedelta(days=days)
        ev = Event(
            slug=f"event-{self.n}", organizer_id=organizer.id, title=title or f"Event {self.n}", description="desc", category=category,
            venue="Venue", city="Lahore", starts_at=start, ends_at=start + timedelta(hours=3),
            image_url=f"/images/events/{category}-1.svg", status=status,
        )
        for i, (price, cap, mx) in enumerate(tiers):
            ev.tiers.append(TicketTier(name=f"Tier {i + 1}", price_cents=price, capacity=cap, max_per_order=mx, sort_order=i))
        self.db.add(ev)
        self.db.commit()
        return ev


@pytest.fixture
def f(app, db):
    return Factory(app, db)


@pytest.fixture
def org(f):
    return f.user("organizer", "org1@example.com", "Org One")


@pytest.fixture
def org2(f):
    return f.user("organizer", "org2@example.com", "Org Two")


@pytest.fixture
def admin(f):
    return f.user("admin", "admin@example.com", "Admin")


@pytest.fixture
def alice(f):
    return f.user("attendee", "alice@example.com", "Alice A")


@pytest.fixture
def bob(f):
    return f.user("attendee", "bob@example.com", "Bob B")


_key = {"n": 0}


def book(client, headers, event, tier_qty, key=None, pay="success"):
    _key["n"] += 1
    return client.post(
        "/api/bookings",
        headers={**headers, "Idempotency-Key": key or f"key-{_key['n']:06d}-abcdef"},
        json={"event_id": event.id, "items": [{"tier_id": t, "quantity": q} for t, q in tier_qty], "simulate_payment": pay},
    )
