# EventFlow load tests (k6)

Status: scripts are implementation-ready. They were exercised only against a local mock HTTP server
(to validate syntax, thresholds, summary files and counters), never against EventFlow on Azure.
No performance numbers exist yet. Fill the results table below only with real measurements.

## Safety rules

- Run these ONLY against the EventFlow URL you own and are authorised to test (your own Container App).
  Never point them at any other host.
- Keep load bounded: the scripts have fixed stages, a peak VU cap and automatic abort thresholds.
- Stop immediately with `Ctrl-C` (k6 ends the run and still writes its summary). To stop the app consuming
  anything further: `az containerapp update -n ca-eventflow -g rg-eventflow --max-replicas 1`, or delete the
  resource group (`scripts/cleanup-azure.sh`).
- `scale-read.js` aborts by itself if more than 10% of requests fail (after 30 s of evaluation).
- `booking-burst.js` writes demo data (simulated payments). Use it only on demo events; it never touches real payments.

## Install k6

- macOS: `brew install k6`
- Windows: `winget install k6 --source winget`
- Debian/Ubuntu: follow https://grafana.com/docs/k6/latest/set-up/install-k6/
- Docker (no install): `docker run --rm -i -v "$PWD":/w -w /w grafana/k6 run -e BASE_URL=... load-tests/smoke.js`

## Scripts

| Script | Purpose | Key env |
|---|---|---|
| `smoke.js` | 1 VU, 30 s, `/health/ready`, `/api/events`, `/api/events/<id>`; threshold failed < 1% | `BASE_URL` |
| `scale-read.js` | Ramping read-only load to trigger HTTP-concurrency autoscaling | `BASE_URL`, `PEAK_VUS` (80), `DURATION_SCALE` (1), `RUN_NAME`, `RESULTS_DIR` |
| `booking-burst.js` | 200 bookings (20 VUs) of 1 ticket, tolerating `409 SOLD_OUT`, then verifies `sold <= capacity` | `BASE_URL`, `EVENT_ID`, `TIER_ID`, `EF_USERS`, `ITERATIONS`, `VUS` |
| `replica-spread.py` | Summarises requests per replica from a `--out json` file | file path |

`k6` does not create output directories: run `mkdir -p load-tests/results` first (the folder exists in git with a `.gitkeep`;
its contents are git-ignored. Commit a summary on purpose with `git add -f`).

## Run

```bash
export BASE_URL=https://<your-app-fqdn>

# 1. smoke (the first request may include a cold start from zero replicas)
k6 run -e BASE_URL=$BASE_URL load-tests/smoke.js

# 2. scaling (about 8 minutes at the defaults; half-size rehearsal first)
k6 run -e BASE_URL=$BASE_URL -e PEAK_VUS=40 -e DURATION_SCALE=0.5 load-tests/scale-read.js
k6 run --out json=load-tests/results/scale-raw.json -e BASE_URL=$BASE_URL load-tests/scale-read.js
python3 load-tests/replica-spread.py load-tests/results/scale-raw.json

# 3. controlled booking burst (credentials from the environment, never committed)
export EF_USERS='attendee@eventflow.demo:<seed password>,attendee01@eventflow.demo:<seed password>'
k6 run -e BASE_URL=$BASE_URL -e EVENT_ID=<id> -e TIER_ID=<tier id> -e EF_USERS="$EF_USERS" load-tests/booking-burst.js
```

Pick an event tier with modest remaining capacity (for example 50) so that both `booked` and `sold_out` outcomes appear.
The teardown prints `sold delta`, which must equal the `bookings_booked` counter, and fails the run if
`sold > capacity`. Afterwards confirm independently:
`curl -s $BASE_URL/api/events/<id> | jq '.tiers[] | {id, capacity, sold, remaining}'`.

Stages of `scale-read.js` at the defaults (`PEAK_VUS=80`): ramp to 20 VUs over 1 min, 40 VUs for about 3 min, 80 VUs
for about 3 min, ramp down over 1 min. `DURATION_SCALE` multiplies every stage duration. Thresholds:
p95 < 1500 ms, failed requests < 2%, plus an abort threshold at 10% failures.

A summary JSON is written to `load-tests/results/<name>-<timestamp>.json`, and a short text summary goes to stdout.

## Watching replicas while the test runs

```bash
# replicas now
az containerapp replica list -n ca-eventflow -g rg-eventflow -o table
# revision-level replica count
az containerapp revision list -n ca-eventflow -g rg-eventflow --query "[].{name:name,replicas:properties.replicas,traffic:properties.trafficWeight}" -o table
# poll every 15 s (stop with Ctrl-C)
while true; do date -u +%T; az containerapp replica list -n ca-eventflow -g rg-eventflow --query "length(@)" -o tsv; sleep 15; done
```

Portal: Container App > Monitoring > Metrics > "Replica Count" (split by revision), plus "Requests", "CPU Usage",
"Memory Working Set Bytes". Scaling decisions depend on polling intervals and cooldown, so expect delays of tens of seconds
to minutes. Do not expect an instant reaction.

## Warning: polling prevents scale to zero

Anything that keeps requesting the app (dashboards that auto-refresh, uptime monitors, the admin operations screen
with live polling, a looping `curl`, an open browser tab) keeps at least one replica alive. For the scale-to-zero
experiment: stop the test, close dashboards and tabs, disable external monitors, and wait for the replica list to become empty
(the scale-down cooldown is typically a few minutes; record what you actually observe).
Note that `az containerapp replica list` itself does not wake the app.

## Results table (fill with REAL measurements only)

Environment under test (fill in): region ____ ; image digest ____ ; cpu/memory ____ ; min/max replicas ____ ;
concurrent-requests rule ____ ; database ____ ; date ____ .

| Run | Script / settings | Peak VUs | Requests | req/s | p50 ms | p95 ms | p99 ms | Error % | Max replicas observed | Time to first scale-out | Time back to 0 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| (not run) | smoke.js | 1 | | | | | | | | | |
| (not run) | scale-read.js | | | | | | | | | | |
| (not run) | booking-burst.js | 20 | | | | | | | | | |

Booking burst integrity: capacity ____ ; sold before ____ ; sold after ____ ; `bookings_booked` ____ ; `bookings_sold_out` ____ ; oversold: yes/no.
