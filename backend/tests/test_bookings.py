from datetime import timedelta

from sqlalchemy import func, select

from app.models import Booking, Event, TicketTier, utcnow
from tests.conftest import book


def sold(db, tier_id):
    db.expire_all()
    return db.scalar(select(TicketTier.sold).where(TicketTier.id == tier_id))


def test_booking_happy_path(client, org, alice, f, db):
    ev = f.event(org, tiers=((2500, 100, 6), (10, 50, 6)))
    t1, t2 = ev.tiers
    r = book(client, f.headers(alice), ev, [(t1.id, 2), (t2.id, 1)])
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["reference"].startswith("EF-") and len(b["reference"]) == 9
    assert b["subtotal_cents"] == 5010 and b["fee_cents"] == 251 and b["total_cents"] == 5261  # 250.5 -> 251 half-up
    assert b["status"] == "confirmed" and b["payment_status"] == "simulated_paid" and b["currency"] == "USD"
    assert len(b["ticket_token"]) >= 30 and b["checked_in_at"] is None and b["attendee"] is None
    assert [i["quantity"] for i in b["items"]] == [2, 1]
    assert b["event"]["id"] == ev.id and b["event"]["remaining"] == 147
    assert sold(db, t1.id) == 2 and sold(db, t2.id) == 1
    mine = client.get("/api/me/bookings", headers=f.headers(alice)).json()
    assert mine["total"] == 1 and mine["items"][0]["ticket_token"] == b["ticket_token"]
    assert client.get(f"/api/bookings/{b['reference']}", headers=f.headers(alice)).json()["reference"] == b["reference"]


def test_booking_requires_auth_and_key(client, org, alice, f):
    ev = f.event(org)
    body = {"event_id": ev.id, "items": [{"tier_id": ev.tiers[0].id, "quantity": 1}]}
    assert client.post("/api/bookings", json=body, headers={"Idempotency-Key": "abcdefgh1"}).status_code == 401
    r = client.post("/api/bookings", json=body, headers=f.headers(alice))
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = client.post("/api/bookings", json=body, headers={**f.headers(alice), "Idempotency-Key": "short"})
    assert r.status_code == 422


def test_sold_out_details(client, org, alice, bob, f, db):
    ev = f.event(org, tiers=((100, 3, 6),))
    t = ev.tiers[0]
    assert book(client, f.headers(alice), ev, [(t.id, 2)]).status_code == 201
    r = book(client, f.headers(bob), ev, [(t.id, 2)])
    assert r.status_code == 409
    e = r.json()["error"]
    assert e["code"] == "SOLD_OUT" and e["details"] == {"tier_id": t.id, "remaining": 1}
    assert sold(db, t.id) == 2
    assert book(client, f.headers(bob), ev, [(t.id, 1)]).status_code == 201
    assert sold(db, t.id) == 3


def test_sold_out_multi_item_rolls_back_everything(client, org, alice, f, db):
    ev = f.event(org, tiers=((100, 10, 6), (100, 1, 6)))
    a, b = ev.tiers
    r = book(client, f.headers(alice), ev, [(a.id, 3), (b.id, 2)])
    assert r.status_code == 409 and r.json()["error"]["details"]["tier_id"] == b.id
    assert sold(db, a.id) == 0 and sold(db, b.id) == 0
    assert db.scalar(select(func.count()).select_from(Booking)) == 0


def test_limits(client, org, alice, f, db):
    ev = f.event(org, tiers=((100, 100, 3), (100, 100, 10)))
    a, b = ev.tiers
    r = book(client, f.headers(alice), ev, [(a.id, 4)])
    assert r.status_code == 409 and r.json()["error"]["code"] == "LIMIT_EXCEEDED"
    r = book(client, f.headers(alice), ev, [(a.id, 3), (b.id, 8)])
    assert r.status_code == 409 and r.json()["error"]["code"] == "LIMIT_EXCEEDED"
    assert book(client, f.headers(alice), ev, [(a.id, 3), (b.id, 7)]).status_code == 201
    r = client.post("/api/bookings", headers={**f.headers(alice), "Idempotency-Key": "zero-qty-key"},
                    json={"event_id": ev.id, "items": [{"tier_id": a.id, "quantity": 0}]})  # fmt: skip
    assert r.status_code == 422
    assert sold(db, a.id) == 3


def test_event_state_and_tier_ownership(client, org, alice, f):
    other = f.event(org)
    ev = f.event(org, tiers=((1, 5, 5),))
    draft = f.event(org, status="draft")
    started = f.event(org, days=-1)
    assert book(client, f.headers(alice), ev, [(other.tiers[0].id, 1)]).status_code == 422  # tier of another event
    assert book(client, f.headers(alice), draft, [(draft.tiers[0].id, 1)]).status_code == 404
    r = book(client, f.headers(alice), started, [(started.tiers[0].id, 1)])
    assert r.status_code == 409 and r.json()["error"]["code"] == "INVALID_STATE"


def test_payment_failure_consumes_nothing(client, org, alice, f, db):
    ev = f.event(org, tiers=((100, 5, 5),))
    r = book(client, f.headers(alice), ev, [(ev.tiers[0].id, 2)], pay="fail")
    assert r.status_code == 402 and r.json()["error"]["code"] == "PAYMENT_FAILED"
    assert sold(db, ev.tiers[0].id) == 0
    assert db.scalar(select(func.count()).select_from(Booking)) == 0


def test_idempotency_same_key_same_body(client, org, alice, f, db):
    ev = f.event(org)
    t = ev.tiers[0]
    r1 = book(client, f.headers(alice), ev, [(t.id, 2)], key="idem-key-0001")
    r2 = book(client, f.headers(alice), ev, [(t.id, 2)], key="idem-key-0001")
    assert (r1.status_code, r2.status_code) == (201, 200)
    assert r1.json()["reference"] == r2.json()["reference"] and r2.json()["ticket_token"] == r1.json()["ticket_token"]
    assert sold(db, t.id) == 2


def test_idempotency_different_body_conflicts(client, org, alice, bob, f, db):
    ev = f.event(org)
    t = ev.tiers[0]
    assert book(client, f.headers(alice), ev, [(t.id, 2)], key="idem-key-0002").status_code == 201
    r = book(client, f.headers(alice), ev, [(t.id, 3)], key="idem-key-0002")
    assert r.status_code == 409 and r.json()["error"]["code"] == "CONFLICT"
    assert sold(db, t.id) == 2
    # the same key for another user is independent
    assert book(client, f.headers(bob), ev, [(t.id, 3)], key="idem-key-0002").status_code == 201


def test_cancel_restores_inventory_once(client, org, alice, f, db):
    ev = f.event(org, days=10)
    t = ev.tiers[0]
    ref = book(client, f.headers(alice), ev, [(t.id, 3)]).json()["reference"]
    assert sold(db, t.id) == 3
    r = client.post(f"/api/bookings/{ref}/cancel", headers=f.headers(alice))
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "cancelled" and j["payment_status"] == "simulated_refunded" and j["cancelled_at"]
    assert sold(db, t.id) == 0
    r2 = client.post(f"/api/bookings/{ref}/cancel", headers=f.headers(alice))
    assert r2.status_code == 200 and r2.json()["cancelled_at"] == j["cancelled_at"]
    assert sold(db, t.id) == 0  # not decremented twice


def test_cancel_24h_rule(client, org, admin, alice, f, db):
    ev = f.event(org, days=1)
    ev.starts_at = utcnow() + timedelta(hours=23)
    ev.ends_at = ev.starts_at + timedelta(hours=2)
    db.merge(ev)
    db.commit()
    t = ev.tiers[0]
    r1 = book(client, f.headers(alice), ev, [(t.id, 1)])
    r2 = book(client, f.headers(alice), ev, [(t.id, 1)])
    ref1, ref2 = r1.json()["reference"], r2.json()["reference"]
    r = client.post(f"/api/bookings/{ref1}/cancel", headers=f.headers(alice))
    assert r.status_code == 409 and r.json()["error"]["code"] == "INVALID_STATE"
    assert sold(db, t.id) == 2
    assert client.post(f"/api/bookings/{ref1}/cancel", headers=f.headers(org)).status_code == 200  # organizer may
    assert client.post(f"/api/bookings/{ref2}/cancel", headers=f.headers(admin)).status_code == 200  # admin may
    assert sold(db, t.id) == 0


def test_cancel_after_check_in_refused(client, org, alice, f, db):
    ev = f.event(org)
    b = book(client, f.headers(alice), ev, [(ev.tiers[0].id, 1)]).json()
    assert client.post("/api/organizer/check-in", headers=f.headers(org), json={"token": b["ticket_token"]}).status_code == 200
    r = client.post(f"/api/bookings/{b['reference']}/cancel", headers=f.headers(alice))
    assert r.status_code == 409 and r.json()["error"]["code"] == "INVALID_STATE"
    assert sold(db, ev.tiers[0].id) == 1


def test_checkin_single_use_and_states(client, org, alice, f):
    ev = f.event(org)
    b = book(client, f.headers(alice), ev, [(ev.tiers[0].id, 1)]).json()
    h = f.headers(org)
    r = client.post("/api/organizer/check-in", headers=h, json={"token": b["ticket_token"]})
    assert r.status_code == 200 and r.json()["result"] == "checked_in" and r.json()["booking"]["checked_in_at"]
    assert r.json()["booking"]["ticket_token"] is None and r.json()["booking"]["attendee"]["email"] == "a***@example.com"
    r = client.post("/api/organizer/check-in", headers=h, json={"token": b["ticket_token"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "ALREADY_CHECKED_IN" and r.json()["error"]["details"]["checked_in_at"]
    assert client.post("/api/organizer/check-in", headers=h, json={"token": "x" * 32}).status_code == 404
    b2 = book(client, f.headers(alice), ev, [(ev.tiers[0].id, 1)]).json()
    client.post(f"/api/bookings/{b2['reference']}/cancel", headers=f.headers(alice))
    r = client.post("/api/organizer/check-in", headers=h, json={"token": b2["ticket_token"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "INVALID_STATE"


def test_booking_visible_in_me_after_other_user(client, org, alice, bob, f):
    ev = f.event(org)
    book(client, f.headers(alice), ev, [(ev.tiers[0].id, 1)])
    assert client.get("/api/me/bookings", headers=f.headers(bob)).json()["total"] == 0
    assert db_events(f) == 1


def db_events(f):
    return f.db.scalar(select(func.count()).select_from(Event))
