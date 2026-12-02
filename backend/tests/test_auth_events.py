from datetime import timedelta

from app.models import utcnow
from tests.conftest import PASSWORD


def test_register_login_me(client):
    r = client.post("/api/auth/register", json={"email": "New@Example.com", "password": "longenough1", "name": "New User"})
    assert r.status_code == 201
    body = r.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 3600
    assert body["user"] == {"id": body["user"]["id"], "email": "new@example.com", "name": "New User", "role": "attendee"}
    assert "x-request-id" in r.headers
    assert client.post("/api/auth/register", json={"email": "new@example.com", "password": "longenough1", "name": "Dup"}).status_code == 409
    r = client.post("/api/auth/login", json={"email": "new@example.com", "password": "longenough1"})
    assert r.status_code == 200
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200 and me.json()["email"] == "new@example.com"
    assert "password" not in me.text


def test_register_cannot_choose_role(client):
    r = client.post("/api/auth/register", json={"email": "x@example.com", "password": "longenough1", "name": "X", "role": "admin"})
    assert r.status_code == 201 and r.json()["user"]["role"] == "attendee"


def test_login_wrong_password_and_validation(client, alice):
    r = client.post("/api/auth/login", json={"email": alice.email, "password": "wrong-password"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHORIZED"
    r = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "whatever1"})
    assert r.status_code == 401
    r = client.post("/api/auth/login", json={"email": "bad", "password": "x"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert client.post("/api/auth/register", json={"email": "a@b.co", "password": "short", "name": "n"}).status_code == 422


def test_me_requires_valid_token(client, alice, f):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).json()["error"]["code"] == "UNAUTHORIZED"


def test_login_rate_limit(client, alice):
    codes = [client.post("/api/auth/login", json={"email": alice.email, "password": "nope-nope"}).status_code for _ in range(12)]
    assert codes[:10] == [401] * 10 and codes[10:] == [429, 429]
    r = client.post("/api/auth/login", json={"email": alice.email, "password": PASSWORD})
    assert r.status_code == 429 and r.json()["error"]["code"] == "RATE_LIMITED" and "retry-after" in r.headers
    # a different email is a different bucket
    assert client.post("/api/auth/login", json={"email": "other@example.com", "password": "nope-nope"}).status_code == 401


def test_event_search_filters_pagination(client, org, f):
    f.event(org, title="Rock Night", category="music", days=5)
    f.event(org, title="Cloud Summit", category="tech", days=10, tiers=((9000, 10, 2),))
    f.event(org, title="Lahore Food Fest", category="food", days=20, tiers=((100, 10, 2),))
    f.event(org, title="Hidden Draft", category="music", status="draft")
    f.event(org, title="Past Gig", category="music", days=-5)
    r = client.get("/api/events")
    assert r.status_code == 200
    j = r.json()
    assert j["total"] == 3 and [e["title"] for e in j["items"]] == ["Rock Night", "Cloud Summit", "Lahore Food Fest"]
    assert j["items"][0]["min_price_cents"] == 2500 and j["items"][0]["remaining"] == 100 and j["items"][0]["currency"] == "USD"
    assert j["items"][0]["starts_at"].endswith("Z")
    assert client.get("/api/events?upcoming=false").json()["total"] == 4
    assert [e["title"] for e in client.get("/api/events?category=tech").json()["items"]] == ["Cloud Summit"]
    assert client.get("/api/events?q=food").json()["total"] == 1
    assert client.get("/api/events?q=venue").json()["total"] == 3  # venue field matched
    assert client.get("/api/events?q=%25").json()["total"] == 0  # wildcard is escaped
    assert [e["title"] for e in client.get("/api/events?sort=price").json()["items"]][0] == "Lahore Food Fest"
    p2 = client.get("/api/events?page=2&page_size=2").json()
    assert p2["page"] == 2 and p2["page_size"] == 2 and len(p2["items"]) == 1 and p2["total"] == 3
    d = (utcnow() + timedelta(days=10)).date().isoformat()
    assert [e["title"] for e in client.get(f"/api/events?date_from={d}&date_to={d}").json()["items"]] == ["Cloud Summit"]
    assert client.get("/api/events?page_size=1000").status_code == 422
    assert client.get("/api/events?category=bogus").status_code == 422
    cats = {c["category"]: c["count"] for c in client.get("/api/events/categories").json()}
    assert cats == {"music": 1, "tech": 1, "food": 1}


def test_event_detail_visibility(client, org, org2, admin, alice, f):
    pub = f.event(org, title="Public One")
    draft = f.event(org, status="draft")
    d = client.get(f"/api/events/{pub.id}")
    assert d.status_code == 200 and d.json()["organizer"]["name"] == "Org One" and len(d.json()["tiers"]) == 1
    assert client.get(f"/api/events/{pub.slug}").json()["id"] == pub.id
    assert client.get(f"/api/events/{draft.id}").status_code == 404
    assert client.get(f"/api/events/{draft.id}", headers=f.headers(alice)).status_code == 404
    assert client.get(f"/api/events/{draft.id}", headers=f.headers(org2)).status_code == 404
    assert client.get(f"/api/events/{draft.id}", headers=f.headers(org)).status_code == 200
    assert client.get(f"/api/events/{draft.id}", headers=f.headers(admin)).status_code == 200
    assert client.get("/api/events/99999").json()["error"]["code"] == "NOT_FOUND"
