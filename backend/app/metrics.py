from __future__ import annotations

import threading
import time
from collections import deque


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.started_monotonic = time.monotonic()
        self.total = 0
        self.errors_5xx = 0
        self.by_status: dict[str, int] = {}
        self.latencies: deque[float] = deque(maxlen=2000)

    def record(self, status: int, duration_ms: float) -> None:
        with self._lock:
            self.total += 1
            if status >= 500:
                self.errors_5xx += 1
            key = str(status)
            self.by_status[key] = self.by_status.get(key, 0) + 1
            self.latencies.append(duration_ms)

    @staticmethod
    def _pct(sorted_vals: list[float], p: float) -> float | None:
        if not sorted_vals:
            return None
        idx = min(len(sorted_vals) - 1, max(0, round(p / 100 * len(sorted_vals) + 0.5) - 1))
        return round(sorted_vals[idx], 2)

    def snapshot(self) -> dict:
        with self._lock:
            vals = sorted(self.latencies)
            return {
                "total": self.total,
                "errors_5xx": self.errors_5xx,
                "by_status": dict(sorted(self.by_status.items())),
                "latency_ms": {
                    "p50": self._pct(vals, 50),
                    "p95": self._pct(vals, 95),
                    "p99": self._pct(vals, 99),
                    "samples": len(vals),
                },
                "window": "since process start (instance-local)",
            }
