import csv
import io
from datetime import timedelta

from sqlalchemy import select

from app.config import get_settings
from app.models import TicketTier, utcnow
from tests.conftest import book


def new_event_body(**over):
    start = utcnow() + timedelta(days=20)
    body = {
        "title": "My Brand New Event", "description": "plain text", "category": "tech", "venue": "Hall 1", "city": "Lahore",
        "starts_at": start.isoformat(), "ends_at": (start + timedelta(hours=4)).isoformat(),
        "tiers": [{"name": "GA", "price_cents": 1000, "capacity": 50, "max_per_order": 4}],
    }  # fmt: skip
    body.update(over)
    return body


def test_attendee_cannot_use_organizer_or_admin_endpoints(client, alice, f):
    h = f.headers(alice)
    for method, url in [("get", "/api/organizer/events"), ("get", "/api/organizer/dashboard"), ("get", "/api/organizer/bookings"),
                        ("get", "/api/organizer/reports.csv"), ("get", "/api/organizer/activity"), ("get", "/api/admin/operations")]:  # fmt: skip
        r = getattr(client, method)(url, headers=h)
        assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN", url
    assert client.post("/api/organizer/events", headers=h, json=new_event_body()).status_code == 403
    assert client.post("/api/organizer/check-in", headers=h, json={"token": "x" * 20}).status_code == 403
    assert client.get("/api/organizer/events").status_code == 401


def test_admin_operations_requires_admin(client, org, admin, f):
    assert client.get("/api/admin/operations", headers=f.headers(org)).status_code == 403
    client.get("/api/events")
    r = client.get("/api/admin/operations", headers=f.headers(admin))
    assert r.status_code == 200
    j = r.json()
    assert j["process"]["rss_bytes"] > 0 and j["process"]["threads"] >= 1
    assert j["requests"]["total"] >= 1 and "p95" in j["requests"]["latency_ms"] and "instance-local" in j["requests"]["window"]
    assert j["database"]["status"] == "ok" and j["database"]["pool_size"] == get_settings().db_pool_size == 10
    assert j["azure"]["configured"] is False and j["azure"]["metrics"] is None and j["azure"]["portal_hint"]
    assert j["system"]["app"] == "eventflow"


def test_event_lifecycle(client, org, f, db):
    h = f.headers(org)
    r = client.post("/api/organizer/events", headers=h, json=new_event_body())
    assert r.status_code == 201
    ev = r.json()
    assert ev["status"] == "draft" and ev["organizer"]["name"] == "Org One" and ev["image_url"] == "/images/events/tech-1.svg"
    assert client.get(f"/api/events/{ev['id']}").status_code == 404
    assert client.post(f"/api/organizer/events/{ev['id']}/publish", headers=h).json()["status"] == "published"
    assert client.get(f"/api/events/{ev['slug']}").status_code == 200
    r = client.patch(f"/api/organizer/events/{ev['id']}", headers=h, json={"title": "Renamed Event", "venue": "Hall 2"})
    assert r.status_code == 200 and r.json()["title"] == "Renamed Event" and r.json()["venue"] == "Hall 2"
    assert client.post(f"/api/organizer/events/{ev['id']}/unpublish", headers=h).json()["status"] == "draft"
    assert client.get("/api/organizer/events", headers=h).json()["total"] == 1


def test_event_create_validation(client, org, f):
    h = f.headers(org)
    start = utcnow() + timedelta(days=5)
    assert client.post("/api/organizer/events", headers=h, json=new_event_body(ends_at=(start - timedelta(hours=1)).isoformat(), starts_at=start.isoformat())).status_code == 422
    past = utcnow() - timedelta(days=1)
    assert client.post("/api/organizer/events", headers=h, json=new_event_body(starts_at=past.isoformat(), ends_at=(past + timedelta(hours=1)).isoformat())).status_code == 422
    assert client.post("/api/organizer/events", headers=h, json=new_event_body(tiers=[])).status_code == 422
    bad_tier = [{"name": "x", "price_cents": 2_000_000, "capacity": 5, "max_per_order": 2}]
    assert client.post("/api/organizer/events", headers=h, json=new_event_body(tiers=bad_tier)).status_code == 422


def test_organizer_ownership_isolation(client, org, org2, admin, alice, f):
    ev1 = f.event(org, status="published")
    b = book(client, f.headers(alice), ev1, [(ev1.tiers[0].id, 1)]).json()
    h2 = f.headers(org2)
    # events: foreign organizer gets 404 for every management route (existence not leaked)
    assert client.patch(f"/api/organizer/events/{ev1.id}", headers=h2, json={"title": "Hijacked"}).status_code == 404
    assert client.post(f"/api/organizer/events/{ev1.id}/unpublish", headers=h2).status_code == 404
    assert client.post(f"/api/organizer/events/{ev1.id}/publish", headers=h2).status_code == 404
    assert client.put(f"/api/organizer/events/{ev1.id}/tiers", headers=h2, json={"tiers": [{"name": "x", "price_cents": 1, "capacity": 5}]}).status_code == 404
    assert client.get("/api/organizer/events", headers=h2).json()["total"] == 0
    # bookings / reports / activity
    assert client.get("/api/organizer/bookings", headers=h2).json()["total"] == 0
    assert client.get("/api/organizer/bookings", headers=h2, params={"event_id": ev1.id}).json()["total"] == 0
    assert len(list(csv.reader(io.StringIO(client.get("/api/organizer/reports.csv", headers=h2).text)))) == 1
    assert client.get("/api/organizer/activity", headers=h2).json()["total"] == 0
    assert client.get(f"/api/bookings/{b['reference']}", headers=h2).status_code == 404
    assert client.post(f"/api/bookings/{b['reference']}/cancel", headers=h2).status_code == 404
    # check-in of a foreign ticket: 403
    r = client.post("/api/organizer/check-in", headers=h2, json={"token": b["ticket_token"]})
    assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN"
    # owner and admin do see it
    h1 = f.headers(org)
    ob = client.get("/api/organizer/bookings", headers=h1).json()
    assert ob["total"] == 1 and ob["items"][0]["ticket_token"] is None and ob["items"][0]["attendee"]["email"] == "a***@example.com"
    assert client.get("/api/organizer/bookings", headers=f.headers(admin)).json()["total"] == 1
    view = client.get(f"/api/bookings/{b['reference']}", headers=h1).json()
    assert view["ticket_token"] is None and view["attendee"]["name"] == "Alice A"
    assert client.get("/api/organizer/activity", headers=h1).json()["total"] >= 1
    assert client.patch(f"/api/organizer/events/{ev1.id}", headers=f.headers(admin), json={"title": "Admin edit"}).status_code == 200


def test_attendee_cannot_read_other_attendees_booking(client, org, alice, bob, f):
    ev = f.event(org)
    b = book(client, f.headers(alice), ev, [(ev.tiers[0].id, 1)]).json()
    r = client.get(f"/api/bookings/{b['reference']}", headers=f.headers(bob))
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    assert client.get("/api/bookings/EF-ZZZZZZ", headers=f.headers(bob)).status_code == 404  # same answer as nonexistent
    assert client.post(f"/api/bookings/{b['reference']}/cancel", headers=f.headers(bob)).status_code == 404
    assert client.get(f"/api/bookings/{b['reference']}").status_code == 401


def test_tier_capacity_cannot_drop_below_sold(client, org, alice, f, db):
    ev = f.event(org, tiers=((1000, 20, 5), (500, 20, 5)))
    a, b = ev.tiers
    book(client, f.headers(alice), ev, [(a.id, 4)])
    h = f.headers(org)
    url = f"/api/organizer/events/{ev.id}/tiers"
    r = client.put(url, headers=h, json={"tiers": [{"id": a.id, "name": "A", "price_cents": 1000, "capacity": 3, "max_per_order": 5}, {"id": b.id, "name": "B", "price_cents": 500, "capacity": 20, "max_per_order": 5}]})
    assert r.status_code == 409
    d = r.json()["error"]
    assert d["code"] == "CONFLICT" and d["details"] == {"tier_id": a.id, "sold": 4}
    # exactly sold is fine; unsold tier b may be deleted; new tier added
    r = client.put(url, headers=h, json={"tiers": [{"id": a.id, "name": "A2", "price_cents": 1200, "capacity": 4, "max_per_order": 5}, {"name": "New", "price_cents": 1, "capacity": 9}]})
    assert r.status_code == 200, r.text
    names = [t["name"] for t in r.json()["tiers"]]
    assert names == ["A2", "New"] and r.json()["tiers"][0]["remaining"] == 0
    # deleting a tier with sales is refused
    r = client.put(url, headers=h, json={"tiers": [{"name": "Only", "price_cents": 1, "capacity": 9}]})
    assert r.status_code == 409 and r.json()["error"]["details"]["tier_id"] == a.id
    db.expire_all()
    assert db.scalar(select(TicketTier.capacity).where(TicketTier.id == a.id)) == 4
    # a tier from another event is rejected
    other = f.event(org)
    r = client.put(url, headers=h, json={"tiers": [{"id": other.tiers[0].id, "name": "x", "price_cents": 1, "capacity": 5}]})
    assert r.status_code == 422


def test_csv_report_formula_injection(client, org, f, db):
    evil = f.user("attendee", "evil@example.com", "=cmd|' /C calc'!A0")
    ev = f.event(org, title="@SUM(1+1) Party")
    b = book(client, f.headers(evil), ev, [(ev.tiers[0].id, 2)]).json()
    r = client.get("/api/organizer/reports.csv", headers=f.headers(org))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0] == ["reference", "event", "tier", "quantity", "total", "status", "payment_status", "created_at", "checked_in_at"]
    assert rows[1][0] == b["reference"] and rows[1][1] == "'@SUM(1+1) Party" and rows[1][3] == "2" and rows[1][4] == "52.50"
    assert rows[1][6] == "simulated_paid"
    # attendee search by name containing a formula still works but name is never emitted unescaped
    assert client.get("/api/organizer/bookings", headers=f.headers(org), params={"q": "evil@"}).json()["total"] == 1
    assert client.get("/api/organizer/bookings", headers=f.headers(org), params={"q": b["reference"][3:7]}).json()["total"] == 1
    assert client.get("/api/organizer/bookings", headers=f.headers(org), params={"status": "cancelled"}).json()["total"] == 0


def test_dashboard(client, org, org2, alice, bob, f):
    ev = f.event(org, tiers=((1000, 10, 5),))
    f.event(org, status="draft")
    t = ev.tiers[0]
    b = book(client, f.headers(alice), ev, [(t.id, 2)]).json()
    book(client, f.headers(bob), ev, [(t.id, 1)])
    client.post("/api/organizer/check-in", headers=f.headers(org), json={"token": b["ticket_token"]})
    d = client.get("/api/organizer/dashboard", headers=f.headers(org)).json()
    assert d["totals"] == {"events": 2, "published": 1, "bookings": 2, "tickets_sold": 3, "revenue_cents": 3150, "sell_through_pct": 30.0, "checked_in": 1}
    assert len(d["trend"]) == 30 and d["trend"][-1]["bookings"] == 2 and d["trend"][-1]["tickets"] == 3 and d["trend"][-1]["revenue_cents"] == 3150
    assert d["upcoming"][0]["sold"] == 3 and d["revenue_is_simulated"] is True and len(d["recent_activity"]) >= 3
    assert len(client.get("/api/organizer/dashboard?days=7", headers=f.headers(org)).json()["trend"]) == 7
    assert client.get("/api/organizer/dashboard?days=5", headers=f.headers(org)).status_code == 422
    other = client.get("/api/organizer/dashboard", headers=f.headers(org2)).json()
    assert other["totals"]["bookings"] == 0 and other["totals"]["events"] == 0


def test_validation_error_exposes_field_map(client, org, f):
    r = client.post("/api/organizer/events", headers=f.headers(org), json=new_event_body(starts_at="not-a-date", title=""))
    assert r.status_code == 422
    d = r.json()["error"]["details"]
    assert d["errors"] and {e["field"] for e in d["errors"]} >= {"starts_at", "title"}
    assert set(d["fields"]) >= {"starts_at", "title"} and all(isinstance(v, str) and v for v in d["fields"].values())
