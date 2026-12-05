#!/usr/bin/env python3
"""Bounded load test with the Python standard library only (runs in Cloud Shell, no k6 needed).

usage: python3 burst.py https://<app-fqdn> [--seconds 120] [--max-requests 10000] [--workers 40]
Mix: 80% public event list, 15% event detail, 5% /api/system/info (shows which replica answered).
Stops at whichever limit comes first. Prints status codes, latency percentiles and replicas seen.
"""

import argparse
import collections
import json
import random
import ssl
import threading
import time
import urllib.error
import urllib.request

p = argparse.ArgumentParser()
p.add_argument("base")
p.add_argument("--seconds", type=int, default=120)
p.add_argument("--max-requests", type=int, default=10000)
p.add_argument("--workers", type=int, default=40)
a = p.parse_args()
base = a.base.rstrip("/")
ctx = ssl.create_default_context()

lock = threading.Lock()
codes = collections.Counter()
replicas = collections.Counter()
lat: list[float] = []
sent = 0
stop_at = time.monotonic() + a.seconds


def get(path):
    t = time.monotonic()
    try:
        with urllib.request.urlopen(base + path, timeout=30, context=ctx) as r:
            body, code = r.read(), r.status
    except urllib.error.HTTPError as e:
        body, code = b"", e.code
    except Exception:
        body, code = b"", "error"
    return code, (time.monotonic() - t) * 1000, body


try:
    slugs = [e["slug"] for e in json.loads(get("/api/events?page_size=20")[2])["items"]] or [None]
except Exception:
    slugs = [None]


def worker():
    global sent
    while True:
        with lock:
            if sent >= a.max_requests or time.monotonic() > stop_at:
                return
            sent += 1
        r = random.random()
        if r < 0.8:
            path = f"/api/events?page_size=12&page={random.randint(1, 2)}"
        elif r < 0.95 and slugs[0]:
            path = f"/api/events/{random.choice(slugs)}"
        else:
            path = "/api/system/info"
        code, ms, body = get(path)
        with lock:
            codes[code] += 1
            lat.append(ms)
            if path == "/api/system/info" and code == 200:
                replicas[json.loads(body).get("replica", "?")] += 1


start = time.monotonic()
threads = [threading.Thread(target=worker, daemon=True) for _ in range(a.workers)]
for t in threads:
    t.start()
while any(t.is_alive() for t in threads):
    time.sleep(10)
    with lock:
        print(f"{time.monotonic() - start:6.0f}s  sent={sent}  codes={dict(codes)}  replicas_seen={len(replicas)}", flush=True)
for t in threads:
    t.join()
lat.sort()
pct = lambda q: lat[min(len(lat) - 1, int(q * len(lat)))] if lat else 0  # noqa: E731
total = sum(codes.values())
five = sum(n for c, n in codes.items() if isinstance(c, int) and c >= 500)
print(f"\nrequests={total} in {time.monotonic() - start:.0f}s  5xx={five}  errors={codes.get('error', 0)}")
print(f"latency ms p50={pct(.5):.0f} p95={pct(.95):.0f} p99={pct(.99):.0f}")
print("status codes:", dict(codes))
print("replicas answering /api/system/info:", dict(replicas))
