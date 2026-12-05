"""v0.4.0 features: pool/cache, chaos endpoint, Key Vault loader, managed identity client_id,
async tickets (queue producer + signed download). Azure is replaced by httpx mock transports."""

import base64
import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app import azure_identity, keyvault
from app.cache import TTLCache
from app.config import get_settings
from app.main import create_app
from app.services import tickets
from tests.conftest import book

TOKEN = "c" * 64


@pytest.fixture
def make_client(app):
    made = []

    def _make(**overrides):
        a = create_app(get_settings().model_copy(update=overrides))
        made.append(a)
        return TestClient(a)

    yield _make
    for a in made:
        a.state.engine.dispose()


@pytest.fixture
def identity(monkeypatch):
    """Fake Container Apps identity endpoint + storage/vault, recording every request."""
    azure_identity.clear_cache()
    monkeypatch.setenv("IDENTITY_ENDPOINT", "http://identity.local/msi/token")
    monkeypatch.setenv("IDENTITY_HEADER", "hdr")
    monkeypatch.setenv("AZURE_CLIENT_ID", "client-123")
    state = {"requests": [], "blobs": {}, "queue": [], "secrets": {}}

    def handler(req: httpx.Request) -> httpx.Response:
        state["requests"].append(req)
        if req.url.host == "identity.local":
            return httpx.Response(200, json={"access_token": f"TOK-{req.url.params['resource']}", "expires_on": str(int(time.time()) + 3600)})
        if req.url.host.endswith(".queue.core.windows.net"):
            state["queue"].append(req.content.decode())
            return httpx.Response(201)
        if req.url.host.endswith(".blob.core.windows.net"):
            name = req.url.path.rsplit("/", 1)[-1]
            return httpx.Response(200, content=state["blobs"][name]) if name in state["blobs"] else httpx.Response(404)
        if req.url.host.endswith(".vault.azure.net"):
            name = req.url.path.rsplit("/", 1)[-1]
            return httpx.Response(200, json={"value": state["secrets"][name]}) if name in state["secrets"] else httpx.Response(404)
        return httpx.Response(500)

    monkeypatch.setattr(azure_identity, "http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    yield state
    azure_identity.clear_cache()


# ---------------------------------------------------------------- pool + cache
def test_pool_settings_applied(app):
    s = get_settings()
    assert (s.db_pool_size, s.db_max_overflow, s.db_pool_timeout) == (10, 5, 10.0)
    assert app.state.engine.pool.size() == 10


def test_ttl_cache_expiry_and_bound():
    c = TTLCache(0.05, max_entries=2)
    c.set("a", 1)
    assert c.get("a") == 1
    c.set("b", 2)
    c.set("c", 3)
    assert c.get("a") is None and c.get("c") == 3  # oldest evicted
    time.sleep(0.06)
    assert c.get("c") is None
    off = TTLCache(0)
    off.set("x", 1)
    assert off.get("x") is None and not off.enabled


def test_event_list_cache_hit(make_client, f, org):
    f.event(org, title="Cached One")
    c = make_client(event_list_cache_seconds=5)
    r1 = c.get("/api/events?page_size=5")
    f.event(org, title="Added Later")
    r2 = c.get("/api/events?page_size=5")
    assert r1.headers["X-Cache"] == "MISS" and r2.headers["X-Cache"] == "HIT"
    assert r1.json() == r2.json() and r2.json()["total"] == 1  # served from cache for up to 5 s
    assert c.get("/api/events?page_size=6").headers["X-Cache"] == "MISS"  # different key


def test_event_list_cache_off_by_default(client):
    assert "X-Cache" not in client.get("/api/events").headers


# ---------------------------------------------------------------- chaos / self-healing
def test_chaos_disabled_by_default(client):
    assert client.post("/api/chaos/liveness-failure", headers={"X-Chaos-Token": TOKEN}).status_code == 404
    assert client.get("/health/live").status_code == 200


def test_chaos_requires_token_and_fails_liveness(make_client):
    c = make_client(chaos_enabled=True, chaos_token=TOKEN)
    assert c.post("/api/chaos/liveness-failure").status_code == 403
    assert c.post("/api/chaos/liveness-failure", headers={"X-Chaos-Token": "wrong" * 4}).status_code == 403
    assert c.get("/health/live").status_code == 200
    r = c.post("/api/chaos/liveness-failure?seconds=30", headers={"X-Chaos-Token": TOKEN})
    assert r.status_code == 202 and r.json()["seconds"] == 30
    live = c.get("/health/live")
    assert live.status_code == 503 and live.json()["reason"] == "chaos"
    assert c.get("/api/events").status_code == 200  # only liveness fails; traffic keeps flowing until restart


def test_chaos_needs_a_real_token(make_client):
    c = make_client(chaos_enabled=True, chaos_token="short")
    assert c.post("/api/chaos/liveness-failure", headers={"X-Chaos-Token": "short"}).status_code == 404


# ---------------------------------------------------------------- managed identity + Key Vault
def test_identity_token_passes_client_id(identity):
    assert azure_identity.get_token("https://vault.azure.net") == "TOK-https://vault.azure.net"
    assert azure_identity.get_token("https://vault.azure.net") == "TOK-https://vault.azure.net"  # cached
    calls = [r for r in identity["requests"] if r.url.host == "identity.local"]
    assert len(calls) == 1 and calls[0].url.params["client_id"] == "client-123"


def test_azure_metrics_token_uses_client_id(identity):
    from app.services import azure_metrics

    with azure_identity.http_client() as c:
        assert azure_metrics._get_token(c) == "TOK-https://management.azure.com/"
    assert identity["requests"][-1].url.params["client_id"] == "client-123"


def test_keyvault_off_without_url():
    env = {}
    assert keyvault.load_secrets_into_env(env)["source"] == "env" and env == {}


def test_keyvault_loads_secrets(identity):
    identity["secrets"].update({"database-url": "postgresql://kv", "jwt-secret": "j" * 40, "chaos-token": TOKEN})
    env = {"KEY_VAULT_URL": "https://kv-test.vault.azure.net/", "DATABASE_URL": "postgresql://old"}
    st = keyvault.load_secrets_into_env(env)
    assert st["source"] == "keyvault" and env["DATABASE_URL"] == "postgresql://kv" and env["CHAOS_TOKEN"] == TOKEN
    assert st["missing"] == ["APPLICATIONINSIGHTS_CONNECTION_STRING"]
    vault_calls = [r for r in identity["requests"] if r.url.host.endswith("vault.azure.net")]
    assert all(r.headers["authorization"] == "Bearer TOK-https://vault.azure.net" for r in vault_calls)


def test_keyvault_falls_back_to_env_or_fails(monkeypatch, identity):
    monkeypatch.setattr(azure_identity, "http_client", lambda: httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    azure_identity.clear_cache()
    env = {"KEY_VAULT_URL": "https://kv.vault.azure.net", "DATABASE_URL": "x", "JWT_SECRET": "y" * 40}
    assert keyvault.load_secrets_into_env(env)["source"] == "env-fallback"
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        keyvault.load_secrets_into_env({"KEY_VAULT_URL": "https://kv.vault.azure.net"})


# ---------------------------------------------------------------- async tickets
TICKETS = {
    "ticket_queue_url": "https://st.queue.core.windows.net/ticket-requests",
    "ticket_blob_container_url": "https://st.blob.core.windows.net/tickets",
}


def test_signed_link_roundtrip_and_expiry():
    s = get_settings().model_copy(update=TICKETS)
    url = tickets.signed_url(s, "EF-ABC123", now=1000)
    q = dict(p.split("=") for p in url.split("?")[1].split("&"))
    assert tickets.verify(s, "EF-ABC123", int(q["exp"]), q["sig"], now=1000)
    assert not tickets.verify(s, "EF-ABC124", int(q["exp"]), q["sig"], now=1000)
    assert not tickets.verify(s, "EF-ABC123", int(q["exp"]), q["sig"], now=1000 + s.ticket_link_ttl_seconds + 1)


def test_booking_enqueues_ticket_and_owner_gets_link(make_client, identity, f, org, alice, bob):
    c = make_client(**TICKETS)
    ev = f.event(org, title="Queue Fest")
    r = book(c, f.headers(alice), ev, [(ev.tiers[0].id, 2)])
    assert r.status_code == 201
    b = r.json()
    assert b["ticket_url"].startswith(f"/api/tickets/{b['reference']}?exp=")
    assert len(identity["queue"]) == 1
    xml = identity["queue"][0]
    msg = json.loads(base64.b64decode(xml.split("<MessageText>")[1].split("</MessageText>")[0]))
    assert msg["reference"] == b["reference"] and msg["event"]["title"] == "Queue Fest" and msg["items"][0]["quantity"] == 2
    q = [r for r in identity["requests"] if "queue" in r.url.host][0]
    assert q.headers["authorization"] == "Bearer TOK-https://storage.azure.com/"
    # the organizer sees the booking but gets no ticket link (no token either)
    assert c.get(f"/api/bookings/{b['reference']}", headers=f.headers(org)).json()["ticket_url"] is None
    assert c.get("/api/me/bookings", headers=f.headers(alice)).json()["items"][0]["ticket_url"]


def test_ticket_download_pending_then_served(make_client, identity, f, org, alice):
    c = make_client(**TICKETS)
    ev = f.event(org)
    b = book(c, f.headers(alice), ev, [(ev.tiers[0].id, 1)]).json()
    pending = c.get(b["ticket_url"])
    assert pending.status_code == 202 and "being generated" in pending.text
    identity["blobs"][f"{b['reference']}.html"] = b"<html>ticket</html>"
    ok = c.get(b["ticket_url"])
    assert ok.status_code == 200 and ok.text == "<html>ticket</html>" and "no-store" in ok.headers["cache-control"]
    blob = [r for r in identity["requests"] if "blob" in r.url.host][-1]
    assert blob.headers["authorization"].startswith("Bearer ") and "sig" not in str(blob.url)
    bad = b["ticket_url"].replace("sig=", "sig=x")
    assert c.get(bad).status_code == 403


def test_queue_failure_does_not_break_booking(make_client, monkeypatch, f, org, alice):
    monkeypatch.setattr(azure_identity, "http_client", lambda: httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    azure_identity.clear_cache()
    c = make_client(**TICKETS)
    ev = f.event(org)
    assert book(c, f.headers(alice), ev, [(ev.tiers[0].id, 1)]).status_code == 201


def test_tickets_off_by_default(client, f, org, alice):
    ev = f.event(org)
    b = book(client, f.headers(alice), ev, [(ev.tiers[0].id, 1)]).json()
    assert b["ticket_url"] is None
    assert client.get(f"/api/tickets/{b['reference']}?exp=9999999999&sig=x").status_code == 404
