from __future__ import annotations

import csv
import io
from collections.abc import Iterable

from ..models import Booking

COLUMNS = [
    "reference",
    "event",
    "tier",
    "quantity",
    "total",
    "status",
    "payment_status",
    "created_at",
    "checked_in_at",
]
_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value) -> str:
    """Neutralise spreadsheet formula injection by prefixing risky cells with a single quote."""
    if value is None:
        return ""
    s = str(value)
    if s.startswith(_DANGEROUS):
        return "'" + s
    return s


def _iso(dt) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ") if dt else ""


def bookings_to_csv(bookings: Iterable[Booking]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for b in bookings:
        w.writerow(
            [
                csv_safe(b.reference),
                csv_safe(b.event.title),
                csv_safe("; ".join(i.tier.name for i in b.items)),
                sum(i.quantity for i in b.items),
                f"{b.total_cents / 100:.2f}",
                csv_safe(b.status),
                csv_safe(b.payment_status),
                _iso(b.created_at),
                _iso(b.checked_in_at),
            ]
        )
    return buf.getvalue()
