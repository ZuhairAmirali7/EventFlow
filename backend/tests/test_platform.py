import json
import logging

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app
from app.services import azure_metrics


def test_health_live_and_ready(client):
    assert client.get("/health/live").json() == {"status": "ok"}
    r = client.get("/health/ready")
    assert r.status_code == 200 and r.json() == {"status": "ready", "checks": {"database": "ok"}}


def test_ready_503_when_db_unreachable(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x:y@127.0.0.1:1/none")
    s = get_settings().model_copy(update={"database_url": "postgresql+psycopg://x:y@127.0.0.1:1/none"})
    c = TestClient(create_app(s))
    assert c.get("/health/live").status_code == 200  # never touches the DB
    r = c.get("/health/ready")
    assert r.status_code == 503 and r.json()["checks"]["database"] == "error"


def test_system_info(client):
    j = client.get("/api/system/info").json()
    assert set(j) == {"app", "version", "revision", "replica", "started_at", "uptime_seconds", "environment"}
    assert j["environment"] == "test" and j["started_at"].endswith("Z")


def test_request_id_and_security_headers(client):
    r = client.get("/health/live", headers={"X-Request-ID": "abc-123-DEF"})
    assert r.headers["x-request-id"] == "abc-123-DEF"
    for bad in ["x" * 65, "has space", "semi;colon", "new\tline", "<script>"]:
        rid = client.get("/health/live", headers={"X-Request-ID": bad}).headers["x-request-id"]
        assert rid != bad and len(rid) == 36
    h = r.headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "strict-origin-when-cross-origin" and "permissions-policy" in h
    csp = h["content-security-policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp and "script-src 'self'" in csp
    assert "strict-transport-security" in h  # APP_ENV=test (not local)


def test_hsts_absent_in_local():
    s = get_settings().model_copy(update={"app_env": "local"})
    c = TestClient(create_app(s))
    assert "strict-transport-security" not in c.get("/health/live").headers


def test_validation_and_unknown_routes_are_json(client):
    r = client.get("/api/unknown")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND" and r.headers["content-type"].startswith("application/json")
    assert client.post("/api/unknown", json={}).status_code == 404
    r = client.get("/api/events?page=0")
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR" and r.json()["error"]["details"]["errors"]
    assert client.get("/health/nope").status_code == 404
    assert client.get("/api/openapi.json").json()["info"]["title"] == "EventFlow API"
    assert client.get("/api/docs").status_code == 200


def test_unhandled_exception_is_500_without_leak(app):
    from fastapi import APIRouter

    r = APIRouter()

    @r.get("/api/_boom")
    def boom():
        raise RuntimeError("secret-internal-detail")

    app.include_router(r)
    c = TestClient(app, raise_server_exceptions=False)
    resp = c.get("/api/_boom")
    assert resp.status_code == 500 and resp.json()["error"]["code"] == "INTERNAL"
    assert "secret-internal-detail" not in resp.text and "Traceback" not in resp.text
    assert "x-request-id" in resp.headers and "x-frame-options" in resp.headers
    assert app.state.metrics.snapshot()["errors_5xx"] >= 1


def test_access_log_is_safe(client, alice, f, caplog):
    caplog.set_level(logging.INFO, logger="eventflow")
    lg = logging.getLogger("eventflow")
    lg.propagate = True  # let caplog capture
    try:
        client.post("/api/auth/login", json={"email": "secret.person@example.com", "password": "SuperSecret!99"})
        client.get("/api/auth/me?token=abc", headers={"Authorization": "Bearer tok-SHOULD-NOT-APPEAR"})
        client.get("/api/bookings/EF-ABCDEF?token=qrtoken", headers=f.headers(alice))
    finally:
        lg.propagate = False
    text = "\n".join(r.getMessage() + json.dumps({k: str(v) for k, v in r.__dict__.items() if k in ("route", "method", "status", "request_id")}) for r in caplog.records)
    for forbidden in ("secret.person", "SuperSecret", "tok-SHOULD", "qrtoken", "Bearer"):
        assert forbidden not in text
    recs = [r for r in caplog.records if r.getMessage() == "request"]
    assert recs and recs[0].route == "/api/auth/login" and recs[0].status == 401 and recs[0].duration_ms >= 0
    assert any(r.route == "/api/bookings/{reference}" for r in recs)


def test_json_formatter_fields():
    from app.logging import JsonFormatter

    rec = logging.LogRecord("eventflow", logging.INFO, __file__, 1, "request", (), None)
    rec.request_id, rec.method, rec.route, rec.status, rec.duration_ms, rec.revision, rec.replica = "r", "GET", "/x", 200, 1.5, "rev", "rep"
    d = json.loads(JsonFormatter().format(rec))
    assert {"ts", "level", "msg", "request_id", "method", "route", "status", "duration_ms", "revision", "replica"} <= set(d)


def test_spa_fallback_and_static_cache(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "images").mkdir()
    (tmp_path / "index.html").write_text("<html>SPA-INDEX</html>")
    (tmp_path / "assets" / "app-123.js").write_text("console.log(1)")
    (tmp_path / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("nope")
    s = get_settings().model_copy(update={"static_dir": str(tmp_path)})
    c = TestClient(create_app(s))
    r = c.get("/some/spa/route")
    assert r.status_code == 200 and "SPA-INDEX" in r.text and r.headers["cache-control"] == "no-cache"
    assert "SPA-INDEX" in c.get("/").text
    a = c.get("/assets/app-123.js")
    assert a.status_code == 200 and a.headers["cache-control"] == "public, max-age=31536000, immutable"
    f = c.get("/favicon.svg")
    assert f.status_code == 200 and "max-age" in f.headers["cache-control"] and "immutable" not in f.headers["cache-control"]
    assert c.get("/assets/missing.js").status_code == 404
    api = c.get("/api/unknown")
    assert api.status_code == 404 and api.json()["error"]["code"] == "NOT_FOUND"
    assert c.get("/health/unknown").status_code == 404
    assert c.get("/../../etc/passwd").status_code in (200, 404) and "root:" not in c.get("/..%2f..%2fetc/passwd").text
    assert c.get("/api/events").status_code == 200  # real API routes still win
    assert c.post("/some/spa/route", json={}).status_code in (404, 405)


def test_azure_metrics_unconfigured_and_mocked(monkeypatch, client, admin, f):
    azure_metrics.reset_cache()
    assert azure_metrics.get_azure_metrics(None)["configured"] is False

    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        if "identity" in request.url.host:
            assert request.headers["x-identity-header"] == "hdr"
            return httpx.Response(200, json={"access_token": "TOKEN"})
        assert request.headers["authorization"] == "Bearer TOKEN" and "WorkingSetBytes" in str(request.url)
        return httpx.Response(200, json={"value": [{"name": {"value": "Replicas"}, "unit": "Count", "timeseries": [{"data": [{"timeStamp": "t1", "average": 2.0}, {"timeStamp": "t2"}]}]}]})

    monkeypatch.setenv("IDENTITY_ENDPOINT", "http://identity.local/msi/token")
    monkeypatch.setenv("IDENTITY_HEADER", "hdr")
    monkeypatch.setattr(azure_metrics, "_http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    out = azure_metrics.get_azure_metrics("/subscriptions/s/resourceGroups/rg/providers/Microsoft.App/containerApps/ca")
    assert out["configured"] is True and out["metrics"]["Replicas"]["average"] == 2.0 and "fetched" in out["source"]

    azure_metrics.reset_cache()

    def boom(request):
        return httpx.Response(500)

    monkeypatch.setattr(azure_metrics, "_http_client", lambda: httpx.Client(transport=httpx.MockTransport(boom)))
    bad = azure_metrics.get_azure_metrics("/subscriptions/s/x")
    assert bad["configured"] is True and bad["metrics"] is None and "error" in bad
    azure_metrics.reset_cache()


def test_seed_and_migrate_scripts(app):
    from sqlalchemy import func, select

    from app.models import Booking, BookingItem, Event, TicketTier
    from app.seed import run_seed

    assert run_seed(app.state.sessionmaker, "TestSeedPw!1") is True
    assert run_seed(app.state.sessionmaker, "TestSeedPw!1") is False  # idempotent
    with app.state.sessionmaker() as db:
        assert db.scalar(select(func.count()).select_from(Event)) == 12
        cats = set(db.scalars(select(Event.category)))
        assert len(cats) == 8
        n = db.scalar(select(func.count()).select_from(Booking))
        assert 120 <= n <= 180
        for t in db.scalars(select(TicketTier)):
            conf = db.scalar(
                select(func.coalesce(func.sum(BookingItem.quantity), 0)).join(Booking).where(BookingItem.tier_id == t.id, Booking.status == "confirmed")
            )
            assert t.sold == conf and 0 <= t.sold <= t.capacity
        assert db.scalar(select(func.count()).select_from(Booking).where(Booking.status == "cancelled")) >= 3
        assert db.scalar(select(func.count()).select_from(Booking).where(Booking.checked_in_at.is_not(None))) >= 3
        floor = db.scalar(select(TicketTier).where(TicketTier.name == "Floor Seating"))
        assert floor.capacity - floor.sold == 3
        c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": "admin@eventflow.demo", "password": "TestSeedPw!1"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "admin"
