import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ticket_render import render_ticket, validate_message  # noqa: E402

MSG = {
    "schema": "eventflow.ticket.v1", "reference": "EF-ABC123", "ticket_token": "tok_x", "attendee": "Alice <script>",
    "event": {"title": "Jazz & Chai", "starts_at": "2026-12-20T15:00:00Z", "venue": "Arts Council", "city": "Karachi"},
    "items": [{"tier": "VIP", "quantity": 2, "subtotal_cents": 5000}], "total_cents": 5250, "currency": "USD",
}


def test_render_escapes_and_contains_fields():
    html = render_ticket(validate_message(dict(MSG)))
    assert "EF-ABC123" in html and "Jazz &amp; Chai" in html and "Sun 20 Dec 2026, 15:00 UTC" in html
    assert "<script>" not in html and "Alice &lt;script&gt;" in html
    assert "USD 52.50" in html and "2 &times; VIP" in html


@pytest.mark.parametrize("bad", [{"schema": "x"}, {**MSG, "reference": "../etc"}, {k: v for k, v in MSG.items() if k != "items"}])
def test_validate_rejects_bad_messages(bad):
    with pytest.raises(ValueError):
        validate_message(bad)
