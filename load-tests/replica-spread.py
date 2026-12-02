#!/usr/bin/env python3
"""Summarise requests per replica/revision from a k6 `--out json=FILE` result.

usage: python3 load-tests/replica-spread.py load-tests/results/scale-raw.json
Counts samples of the `replica_requests` counter (the ~5% of iterations that hit /api/system/info).
"""
import collections
import json
import sys

if len(sys.argv) != 2:
    sys.exit(__doc__)

by_replica = collections.Counter()
by_revision = collections.Counter()
with open(sys.argv[1], encoding="utf-8") as fh:
    for line in fh:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("type") != "Point" or row.get("metric") != "replica_requests":
            continue
        tags = row["data"].get("tags", {})
        by_replica[tags.get("replica", "?")] += int(row["data"].get("value", 1))
        by_revision[tags.get("revision", "?")] += int(row["data"].get("value", 1))

total = sum(by_replica.values())
print(f"sampled /api/system/info responses: {total}")
print(f"distinct replicas observed: {len(by_replica)}")
for name, n in by_replica.most_common():
    print(f"  {n:6d}  {100 * n / max(total, 1):5.1f}%  {name}")
print("by revision:")
for name, n in by_revision.most_common():
    print(f"  {n:6d}  {name}")
