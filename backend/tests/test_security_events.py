"""Security event logging (SIEM telemetry): generation, schema and sensitive-data exclusion."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.client_ip import resolve_client_ip
from app.config import get_settings
from app.logging import JsonFormatter
from app.security_events import _clean_ctx, account_pseudonym, suspicious_indicators
from tests.conftest import PASSWORD

ENVELOPE = {
    "ts", "level", "msg", "log_type", "schema", "event_type", "outcome", "severity", "request_id", "source_ip",
    "endpoint", "method", "status", "revision", "replica", "environment", "user_id", "user_role", "ctx",
}  # fmt: skip


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.setFormatter(JsonFormatter())
        self.lines: list[str] = []

    def emit(self, record):
        self.lines.append(self.format(record))


@pytest.fixture
def seclog():
    """Captures every JSON line the app writes, exactly as it reaches stdout / Log Analytics."""
    lg = logging.getLogger("eventflow")
    cap, old = _Capture(), lg.level
    lg.addHandler(cap)
    lg.setLevel(logging.INFO)
    try:
        yield cap
    finally:
        lg.removeHandler(cap)
        lg.setLevel(old)


def events(cap, event_type=None):
    out = [json.loads(line) for line in cap.lines]
    out = [e for e in out if e.get("log_type") == "security"]
    return [e for e in out if event_type is None or e["event_type"] == event_type]


@pytest.fixture
def proxy_hops(app):
    s = app.state.settings
    old = s.trusted_proxy_hops
    s.trusted_proxy_hops = 1
    yield
    s.trusted_proxy_hops = old


# ------------------------------------------------------------------ authentication


def test_failed_login_event_schema_and_no_secrets(client, alice, seclog):
    r = client.post("/api/auth/login", json={"email": alice.email, "password": "Wr0ng-S3cret!"}, headers={"X-Request-ID": "req-abc-123"})
    assert r.status_code == 401
    [e] = events(seclog, "auth.login.failure")
    assert ENVELOPE <= set(e)
    assert e["schema"] == "eventflow.security/1" and e["msg"] == "security_event"
    assert e["outcome"] == "failure" and e["severity"] == "low" and e["status"] == 401
    assert e["endpoint"] == "/api/auth/login" and e["method"] == "POST"
    assert e["request_id"] == "req-abc-123" == r.headers["x-request-id"]
    assert e["environment"] == "test" and e["user_id"] == alice.id
    assert e["ctx"]["account_exists"] is True and e["ctx"]["reason"] == "invalid_credentials"
    assert e["ctx"]["target_account"] == account_pseudonym(alice.email, get_settings().jwt_secret)
    assert e["ts"].endswith("Z")
    raw = "\n".join(seclog.lines)
    assert "Wr0ng-S3cret!" not in raw and alice.email not in raw and "password" not in raw.lower()


def test_unknown_account_failure_has_no_user(client, seclog):
    client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "whatever1"})
    [e] = events(seclog, "auth.login.failure")
    assert e["user_id"] is None and e["ctx"]["account_exists"] is False
    assert "ghost@example.com" not in "\n".join(seclog.lines)


def test_successful_login_and_register(client, alice, seclog):
    assert client.post("/api/auth/login", json={"email": alice.email, "password": PASSWORD}).status_code == 200
    [e] = events(seclog, "auth.login.success")
    assert e["outcome"] == "success" and e["severity"] == "info" and e["user_id"] == alice.id and e["user_role"] == "attendee"
    raw = "\n".join(seclog.lines)
    assert PASSWORD not in raw and "access_token" not in raw and "eyJ" not in raw  # no JWT
    client.post("/api/auth/register", json={"email": "n@example.com", "password": "longenough1", "name": "N"})
    assert len(events(seclog, "auth.register.success")) == 1
    assert not events(seclog, "auth.login.repeated_failure")


def test_repeated_failures_emit_detection_once(client, alice, seclog):
    for _ in range(7):
        assert client.post("/api/auth/login", json={"email": alice.email, "password": "nope-nope"}).status_code == 401
    assert len(events(seclog, "auth.login.failure")) == 7
    [d] = events(seclog, "auth.login.repeated_failure")
    assert d["severity"] == "high" and d["outcome"] == "detected"
    assert d["ctx"]["failure_count"] == 5 and d["ctx"]["window_seconds"] == 300


def test_rate_limit_violation_logged(client, alice, seclog):
    for _ in range(11):
        client.post("/api/auth/login", json={"email": alice.email, "password": "nope-nope"})
    [e] = events(seclog, "auth.rate_limited")
    assert e["status"] == 429 and e["outcome"] == "blocked" and e["severity"] == "medium"
    assert e["ctx"]["retry_after_seconds"] >= 1


# ------------------------------------------------------------------ tokens


def test_missing_invalid_expired_tokens(client, alice, seclog):
    assert client.get("/api/auth/me").status_code == 401
    [m] = events(seclog, "authz.unauthenticated")
    assert m["ctx"]["reason"] == "missing_token" and m["endpoint"] == "/api/auth/me"

    assert client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401
    s = get_settings()
    expired = jwt.encode(
        {"sub": str(alice.id), "role": "attendee", "exp": datetime.now(UTC) - timedelta(minutes=5)}, s.jwt_secret, algorithm="HS256"
    )
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    forged = jwt.encode({"sub": str(alice.id), "exp": datetime.now(UTC) + timedelta(hours=1)}, "x" * 40, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    reasons = [e["ctx"]["reason"] for e in events(seclog, "auth.token.invalid")]
    assert reasons == ["invalid_signature_or_format", "expired", "invalid_signature_or_format"]
    raw = "\n".join(seclog.lines)
    assert expired not in raw and forged not in raw and "Bearer" not in raw


def test_public_endpoint_with_bad_token_not_logged(client, seclog):
    client.get("/api/events", headers={"Authorization": "Bearer junk"})
    assert events(seclog) == []


# ------------------------------------------------------------------ authorization


def test_admin_endpoint_denied_for_attendee_and_organizer(client, alice, org, f, seclog):
    assert client.get("/api/admin/operations", headers=f.headers(alice)).status_code == 403
    assert client.get("/api/admin/operations", headers=f.headers(org)).status_code == 403
    denied = events(seclog, "authz.admin_denied")
    assert [(e["user_id"], e["user_role"]) for e in denied] == [(alice.id, "attendee"), (org.id, "organizer")]
    assert all(e["status"] == 403 and e["severity"] == "medium" and e["endpoint"] == "/api/admin/operations" for e in denied)
    assert denied[0]["ctx"]["required_role"] == "admin"


def test_organizer_endpoint_denied_for_attendee(client, alice, f, seclog):
    assert client.get("/api/organizer/dashboard", headers=f.headers(alice)).status_code == 403
    [e] = events(seclog, "authz.organizer_denied")
    assert e["severity"] == "low" and e["user_id"] == alice.id


def test_ordinary_403_is_not_an_authz_event(client, alice, bob, org, f, seclog):
    """Booking ownership failures etc. are business rules, not admin-access attempts."""
    client.get("/api/bookings/EF-NOPE", headers=f.headers(bob))
    assert not events(seclog, "authz.admin_denied")


def test_admin_privileged_actions_audited(client, admin, org, f, seclog):
    assert client.get("/api/admin/operations", headers=f.headers(admin)).status_code == 200
    [e] = events(seclog, "admin.operations.view")
    assert e["outcome"] == "success" and e["user_id"] == admin.id
    ev = f.event(org, status="draft")
    assert client.post(f"/api/organizer/events/{ev.id}/publish", headers=f.headers(admin)).status_code == 200
    [p] = events(seclog, "privileged.event.publish")
    assert p["ctx"]["on_behalf_of_other_organizer"] is True and p["ctx"]["event_id"] == ev.id
    assert client.get("/api/organizer/reports.csv", headers=f.headers(org)).status_code == 200
    [x] = events(seclog, "privileged.data_export")
    assert x["ctx"]["export"] == "bookings_csv" and x["user_id"] == org.id
    assert not events(seclog, "authz.admin_denied")


# ------------------------------------------------------------------ suspicious input


def test_suspicious_validation_failure_logged_without_value(client, seclog):
    payload = "<script>alert(1)</script>"
    r = client.post("/api/auth/login", json={"email": payload, "password": "x"})
    assert r.status_code == 422
    [e] = events(seclog, "input.suspicious_validation_failure")
    assert e["ctx"]["indicators"] == ["xss"] and "email" in e["ctx"]["fields"]
    assert payload not in "\n".join(seclog.lines)


def test_ordinary_validation_failure_not_logged(client, seclog):
    assert client.post("/api/auth/login", json={"email": "bad", "password": "x"}).status_code == 422
    assert events(seclog) == []


def test_indicator_detection():
    assert suspicious_indicators(["' OR 1=1 --"]) == ["sqli"]
    assert suspicious_indicators(["../../etc/passwd"]) == ["path_traversal"]
    assert suspicious_indicators(["Rock Night", 5, None, "jane@example.com"]) == []


def test_ctx_sanitiser_drops_sensitive_keys():
    out = _clean_ctx({"password": "p", "token": "t", "Authorization": "Bearer x", "email": "a@b.c", "reason": "x" * 500, "n": 3})
    assert out == {"reason": "x" * 120, "n": 3}


# ------------------------------------------------------------------ source IP trust


def _scope(xff=None, client=("10.0.0.5", 1234)):
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return {"type": "http", "headers": headers, "client": client}


def test_client_ip_resolution():
    # behind ACA ingress (1 hop): the rightmost entry is the one ingress appended
    assert resolve_client_ip(_scope("6.6.6.6, 203.0.113.9"), 1) == "203.0.113.9"
    assert resolve_client_ip(_scope("203.0.113.9"), 1) == "203.0.113.9"
    assert resolve_client_ip(_scope("203.0.113.9:5555"), 1) == "203.0.113.9"
    assert resolve_client_ip(_scope("[2001:db8::1]:443"), 1) == "2001:db8::1"
    assert resolve_client_ip(_scope(None), 1) is None  # missing proxy header: do not guess
    assert resolve_client_ip(_scope("evil<script>"), 1) is None
    # local: forwarding headers ignored
    assert resolve_client_ip(_scope("6.6.6.6"), 0) == "10.0.0.5"
    assert resolve_client_ip(_scope(None, client=("testclient", 1)), 0) is None


def test_spoofed_forwarded_for_cannot_change_logged_ip_or_bypass_limit(client, alice, seclog, proxy_hops):
    codes = []
    for i in range(12):
        r = client.post(
            "/api/auth/login",
            json={"email": alice.email, "password": "nope-nope"},
            headers={"X-Forwarded-For": f"1.1.1.{i}, 198.51.100.7"},
        )
        codes.append(r.status_code)
    assert codes[:10] == [401] * 10 and codes[10:] == [429, 429]  # rotation of the spoofed part does not help
    ips = {e["source_ip"] for e in events(seclog)}
    assert ips == {"198.51.100.7"}
