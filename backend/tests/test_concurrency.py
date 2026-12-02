from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models import Booking, TicketTier, utcnow
from tests.conftest import book


def run_parallel(fn, n):
    with ThreadPoolExecutor(max_workers=n) as ex:
        futs = [ex.submit(fn, i) for i in range(n)]
        return [x.result() for x in futs]


def test_oversell_protection_30_threads_capacity_5(app, org, f, db):
    ev = f.event(org, tiers=((1000, 5, 1),))
    tier = ev.tiers[0]
    users = [f.user("attendee") for _ in range(30)]
    heads = [f.headers(u) for u in users]
    client = TestClient(app)
    res = run_parallel(lambda i: book(client, heads[i], ev, [(tier.id, 1)], key=f"concurrent-key-{i:04d}"), 30)
    codes = [r.status_code for r in res]
    assert codes.count(201) == 5, codes
    assert codes.count(409) == 25 and all(r.json()["error"]["code"] == "SOLD_OUT" for r in res if r.status_code == 409)
    db.expire_all()
    assert db.scalar(select(TicketTier.sold).where(TicketTier.id == tier.id)) == 5
    assert db.scalar(select(func.count()).select_from(Booking)) == 5
    assert len({r.json()["reference"] for r in res if r.status_code == 201}) == 5


def test_parallel_checkin_single_success(app, org, alice, f):
    ev = f.event(org)
    client = TestClient(app)
    token = book(client, f.headers(alice), ev, [(ev.tiers[0].id, 1)]).json()["ticket_token"]
    h = f.headers(org)
    res = run_parallel(lambda i: client.post("/api/organizer/check-in", headers=h, json={"token": token}), 10)
    codes = sorted(r.status_code for r in res)
    assert codes == [200] + [409] * 9
    assert all(r.json()["error"]["code"] == "ALREADY_CHECKED_IN" for r in res if r.status_code == 409)


def test_parallel_cancel_restores_inventory_once(app, org, alice, bob, f, db):
    ev = f.event(org, tiers=((1000, 20, 6),))
    tier = ev.tiers[0]
    client = TestClient(app)
    book(client, f.headers(bob), ev, [(tier.id, 3)])  # unrelated booking stays
    ref = book(client, f.headers(alice), ev, [(tier.id, 4)]).json()["reference"]
    h = f.headers(alice)
    res = run_parallel(lambda i: client.post(f"/api/bookings/{ref}/cancel", headers=h), 10)
    assert [r.status_code for r in res] == [200] * 10
    db.expire_all()
    assert db.scalar(select(TicketTier.sold).where(TicketTier.id == tier.id)) == 3


def test_parallel_identical_idempotent_requests_one_booking(app, org, alice, f, db):
    ev = f.event(org, tiers=((1000, 20, 6),))
    tier = ev.tiers[0]
    client = TestClient(app)
    h = f.headers(alice)
    res = run_parallel(lambda i: book(client, h, ev, [(tier.id, 2)], key="same-key-for-all"), 10)
    codes = sorted(r.status_code for r in res)
    assert codes == [200] * 9 + [201], codes
    assert len({r.json()["reference"] for r in res}) == 1
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Booking)) == 1
    assert db.scalar(select(TicketTier.sold).where(TicketTier.id == tier.id)) == 2


def test_parallel_cancel_vs_checkin_never_both(app, org, alice, f, db):
    ev = f.event(org, days=10)
    client = TestClient(app)
    b = book(client, f.headers(alice), ev, [(ev.tiers[0].id, 1)]).json()
    ha, ho = f.headers(alice), f.headers(org)

    def op(i):
        if i % 2:
            return client.post("/api/organizer/check-in", headers=ho, json={"token": b["ticket_token"]})
        return client.post(f"/api/bookings/{b['reference']}/cancel", headers=ha)

    run_parallel(op, 8)
    db.expire_all()
    bk = db.scalars(select(Booking)).one()
    assert not (bk.status == "cancelled" and bk.checked_in_at is not None)
    tier_sold = db.scalar(select(TicketTier.sold))
    assert tier_sold == (0 if bk.status == "cancelled" else 1)
    assert utcnow() - timedelta(minutes=1) < utcnow()
