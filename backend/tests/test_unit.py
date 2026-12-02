import csv
import io
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.config import DEFAULT_JWT_SECRET, Settings
from app.metrics import Metrics
from app.schemas import BookingCreate, EventCreate, RegisterIn
from app.security import SlidingWindowLimiter
from app.services.booking_service import compute_request_hash
from app.services.csv_export import bookings_to_csv, csv_safe
from app.services.inventory import REF_ALPHABET, REF_RE, calc_fee, generate_reference


@pytest.mark.parametrize(
    "subtotal,fee", [(0, 0), (5000, 250), (2500, 125), (10, 1), (9, 0), (11, 1), (30, 2), (10, 1), (990, 50), (1, 0), (10_000_000, 500_000)]
)
def test_fee_half_up(subtotal, fee):
    # round(subtotal * 5 / 100) half-up: 30*5/100 = 1.5 -> 2 ; 10*5/100 = .5 -> 1 ; 9 -> .45 -> 0
    assert calc_fee(subtotal) == fee


def test_reference_format():
    for _ in range(500):
        r = generate_reference()
        assert REF_RE.match(r)
        assert all(c in REF_ALPHABET for c in r[3:])
    assert not set("0O1IL").intersection(REF_ALPHABET)


def test_csv_formula_injection():
    for bad in ["=1+1", "+cmd", "-2", "@SUM(A1)", "\tTAB", "\rCR"]:
        assert csv_safe(bad) == "'" + bad
    assert csv_safe("normal") == "normal"
    assert csv_safe(None) == ""


def test_csv_escaping_roundtrip():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    b = SimpleNamespace(
        reference="EF-ABCDEF", event=SimpleNamespace(title='=HYPERLINK("x","y"), "quoted"'),
        items=[SimpleNamespace(tier=SimpleNamespace(name="A, B"), quantity=2)], total_cents=5250, status="confirmed",
        payment_status="simulated_paid", created_at=now, checked_in_at=None,
    )  # fmt: skip
    rows = list(csv.reader(io.StringIO(bookings_to_csv([b]))))
    assert rows[0][0] == "reference" and rows[1][1].startswith("'=HYPERLINK")
    assert rows[1][2] == "A, B" and rows[1][4] == "52.50" and rows[1][8] == ""


def test_validation_models():
    with pytest.raises(ValidationError):
        RegisterIn(email="not-an-email", password="longenough", name="x")
    with pytest.raises(ValidationError):
        RegisterIn(email="a@b.co", password="short", name="x")
    assert RegisterIn(email="A@B.CO", password="longenough", name=" Zed ").email == "a@b.co"
    with pytest.raises(ValidationError):
        BookingCreate(event_id=1, items=[{"tier_id": 1, "quantity": 0}])
    with pytest.raises(ValidationError):
        BookingCreate(event_id=1, items=[])
    with pytest.raises(ValidationError):
        BookingCreate(event_id=1, items=[{"tier_id": 1, "quantity": 1}], simulate_payment="maybe")
    base = dict(title="Valid title", category="music", venue="v", city="c", starts_at="2030-01-01T10:00:00Z", ends_at="2030-01-01T12:00:00Z")
    with pytest.raises(ValidationError):
        EventCreate(**base, tiers=[])
    with pytest.raises(ValidationError):
        EventCreate(**base, tiers=[{"name": "t", "price_cents": -1, "capacity": 1}])
    with pytest.raises(ValidationError):
        EventCreate(**base, image_url="javascript:alert(1)", tiers=[{"name": "t", "price_cents": 1, "capacity": 1}])
    ok = EventCreate(**base, image_url="/images/x.svg", tiers=[{"name": "t", "price_cents": 0, "capacity": 5}])
    assert ok.tiers[0].max_per_order == 6


def test_request_hash_order_insensitive():
    a = BookingCreate(event_id=1, items=[{"tier_id": 1, "quantity": 1}, {"tier_id": 2, "quantity": 2}])
    b = BookingCreate(event_id=1, items=[{"tier_id": 2, "quantity": 2}, {"tier_id": 1, "quantity": 1}])
    c = BookingCreate(event_id=1, items=[{"tier_id": 2, "quantity": 3}, {"tier_id": 1, "quantity": 1}])
    assert compute_request_hash(a) == compute_request_hash(b) != compute_request_hash(c)


def test_rate_limiter_window():
    lim = SlidingWindowLimiter(3, 60)
    assert [lim.hit("k")[0] for _ in range(4)] == [True, True, True, False]
    assert lim.hit("other")[0]


def test_metrics_percentiles():
    m = Metrics()
    for i in range(1, 101):
        m.record(200, float(i))
    m.record(500, 1.0)
    s = m.snapshot()
    assert s["total"] == 101 and s["errors_5xx"] == 1 and s["by_status"] == {"200": 100, "500": 1}
    assert 49 <= s["latency_ms"]["p50"] <= 52 and s["latency_ms"]["p99"] >= 98


def test_metrics_reservoir_bounded():
    m = Metrics()
    for _ in range(3000):
        m.record(200, 1.0)
    assert m.snapshot()["latency_ms"]["samples"] == 2000


def test_settings_secret_rules():
    with pytest.raises(ValueError):
        Settings(app_env="production", jwt_secret=DEFAULT_JWT_SECRET, _env_file=None)
    with pytest.raises(ValueError):
        Settings(app_env="production", jwt_secret="short", _env_file=None)
    assert Settings(app_env="production", jwt_secret="x" * 40, _env_file=None).app_env == "production"
    assert Settings(app_env="local", _env_file=None).app_env == "local"
    assert Settings(database_url="postgres://u:p@h/db", _env_file=None).database_url.startswith("postgresql+psycopg://")
