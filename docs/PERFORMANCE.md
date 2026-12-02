# EventFlow performance and scaling

Status as of 2026-11-29: the local container baseline in section 2 was measured in the build sandbox. **No cloud measurement exists yet.** Every cell marked `<TO FILL ...>` must be filled only from a real run and must reference its evidence file. Do not estimate.

## 1. Methodology

Scripts live in `load-tests/` (details and safety rules: [load-tests/README.md](../load-tests/README.md)). They were validated only with `k6 inspect` and runs against a local mock HTTP server; they have never been run against EventFlow on Azure.

| Script | Purpose | Shape |
|---|---|---|
| `smoke.js` | Correctness and cold-start check, read-only | 1 VU, 30 s: `/health/ready`, `/api/events`, `/api/events/<id>`. Thresholds: failed < 1%, p95 < 2000 ms. The setup call allows a 90 s timeout so a scale-from-zero cold start is not counted as a failure |
| `scale-read.js` | Trigger HTTP-concurrency autoscaling with read-only traffic | Stages at defaults (`PEAK_VUS=80`, `DURATION_SCALE=1`): ramp to 20 VUs over 60 s, 40 VUs for ~3 min, 80 VUs for ~3 min, ramp down over 60 s (about 8 minutes). Thresholds p95 < 1500 ms and failed < 2%; aborts itself above 10% failures (after 30 s) |
| `booking-burst.js` | Controlled write test of inventory integrity on demo data | 200 bookings of 1 ticket with 20 VUs, tolerates `409 SOLD_OUT`; teardown checks `sold <= capacity` and that the sold delta equals the booked counter |
| `replica-spread.py` | Requests per replica from a `--out json` file | Post-processing |

Rules: run only against the URL you own; bounded stages and VU cap; stop with Ctrl-C or `az containerapp update --max-replicas 1`; close dashboards and pollers before the idle experiment because any polling keeps a replica alive.

### Scale-rule configuration under test (from `infra/main.bicep`)

| Setting | Value |
|---|---|
| Per-replica resources | 0.25 vCPU / 0.5 GiB |
| Minimum / maximum replicas | 0 / 5 |
| Scale rule | `http` with `concurrentRequests = 10` |
| Probes | startup and liveness `/health/live`; readiness `/health/ready` |
| Database | `<TO FILL: Neon free tier, Singapore, plan/limits as observed>` |
| Region | Southeast Asia (resource group `rg-eventflow`) |

### Experiment procedure

1. Record the environment: image digest, revision name, region, DB, `az containerapp show` resource and scale JSON (`scripts/evidence-capture.sh`).
2. Confirm zero replicas (`az containerapp replica list`); then run `smoke.js` and record the first-request latency (cold start) and the steady-state latency.
3. Start a replica watcher (`load-tests/README.md`, "Watching replicas") and run `scale-read.js` with a half-size rehearsal first (`PEAK_VUS=40 DURATION_SCALE=0.5`), then the full run with `--out json=...`.
4. Capture: replica count over time, requests/s, p50/p95/p99, error rate, CPU and memory per replica (Azure Monitor), the time of the first scale-out, and the replica distribution (`replica-spread.py`).
5. Stop all traffic and pollers. Record when the replica count returns to zero.
6. Run `booking-burst.js` on a demo tier with modest capacity (for example 50) and verify the independent `curl` check that `sold <= capacity`.
7. Optional, if budget allows: repeat step 3 with `--max-replicas 1` for a single-replica comparison under the same workload.

Scaling is driven by Azure's sampling and cooldown; no number of seconds is promised here.

## 2. Local container baseline (sandbox)

Measured **locally on 2026-11-29 in the build sandbox**, not on Azure and not on the official base image. The sandbox could not reach any container registry, so the image was built from the repository `Dockerfile` using **locally assembled stand-in base images** (Ubuntu 24.04 with Python 3.12 / Node 22) passed through the `NODE_IMAGE` / `PYTHON_IMAGE` build args. Build log: [docs/evidence/local/docker-build.log](evidence/local/docker-build.log).

| Measurement | Value | Caveat |
|---|---|---|
| Image size on disk | 323 MB (81 MB compressed content) | Includes the stand-in Ubuntu-based Python base. The size with the official `python:3.12-slim-bookworm` is **not yet measured**: `<TO FILL: docker image ls size with official base>` |
| Run as | uid 10001 (non-root), read-only root filesystem, `--cap-drop ALL`, `--cpus 0.25`, `--memory 512m` | Matches the compose `app` service and the CI smoke step |
| Idle memory (container) | about 65 MiB | `docker stats`, sandbox |
| Memory after one booking journey | about 106 MiB (in-app RSS 132 MB as reported by the admin endpoint) | Container figure and RSS use different accounting; both well under 512 MiB |
| Endpoints | `/health/live`, `/health/ready`, `/api/system/info`, the SPA and deep links answered correctly | |
| Security headers | CSP, `X-Frame-Options: DENY`, `nosniff`, HSTS present | HSTS depends on `APP_ENV` not being `local` |
| End-to-end journey | login, book, idempotent replay returns the same reference, oversell attempt gives `409 SOLD_OUT`, foreign organizer check-in `403`, owner check-in OK, re-check-in `ALREADY_CHECKED_IN`, dashboard, CSV export, attendee on admin operations `403`: all passed | One scripted pass, not a repeated measurement |
| Backend tests | 68 passed, ruff clean; includes the four concurrency cases in [ARCHITECTURE.md](ARCHITECTURE.md) section 5.5 | PostgreSQL in the sandbox |
| Frontend | 51 vitest tests passed; lint, typecheck, build pass | |
| Frontend bundle | main entry chunk about 74.6 KB gzip; recharts (trend chart) and the QR scanner are lazy-loaded route chunks | |

These numbers show the app fits the 0.25 vCPU / 0.5 GiB envelope in memory terms. They say nothing about throughput or latency under load; CPU throttling at 0.25 vCPU under load is exactly what the cloud run must measure.

## 3. Cloud results (TO FILL after execution)

Environment under test:

| Item | Value |
|---|---|
| Date and time window (UTC) | `<TO FILL>` |
| Image reference and digest | `<TO FILL: docker.io/<user>/eventflow@sha256:...>` |
| Revision name and app version | `<TO FILL: from /api/system/info>` |
| Region | Southeast Asia |
| cpu / memory / min / max | `<TO FILL: from az containerapp show>` (expected 0.25 / 0.5Gi / 0 / 5) |
| Concurrency rule | `<TO FILL>` (expected 10) |
| Database | `<TO FILL>` |
| k6 version and client location | `<TO FILL>` |

### 3.1 Latency, throughput, errors

| Run | Script / settings | Peak VUs | Requests | req/s | p50 ms | p95 ms | p99 ms | Error % | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| Smoke, warm | `smoke.js` | 1 | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO CAPTURE: load-tests/results/...>` |
| Scale read | `scale-read.js` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO CAPTURE>` |
| Scale read, max 1 replica (optional) | `scale-read.js` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO CAPTURE>` |
| Booking burst | `booking-burst.js` | 20 | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO CAPTURE>` |

### 3.2 Scaling behaviour

| Measurement | Value | Evidence |
|---|---|---|
| Replicas before load | `<TO FILL>` | `<TO CAPTURE: az containerapp replica list>` |
| Cold start: first request latency from zero | `<TO FILL ms>` | `<TO CAPTURE: smoke.js setup timing / curl -w>` |
| Time from load start to first additional replica | `<TO FILL s>` | `<TO CAPTURE: Replica Count chart / watcher log>` |
| Maximum replicas observed (limit 5) | `<TO FILL>` | `<TO CAPTURE>` |
| Request distribution across replicas | `<TO FILL>` | `<TO CAPTURE: replica-spread.py output>` |
| Per-replica CPU and memory at peak | `<TO FILL>` | `<TO CAPTURE: Azure Monitor chart>` |
| Time from end of load to zero replicas | `<TO FILL min>` | `<TO CAPTURE>` |

### 3.3 Booking burst integrity

| Item | Value |
|---|---|
| Tier capacity | `<TO FILL>` |
| `sold` before / after | `<TO FILL>` / `<TO FILL>` |
| `bookings_booked` / `bookings_sold_out` counters | `<TO FILL>` / `<TO FILL>` |
| Oversold? | `<TO FILL: yes/no>` |

### 3.4 Interpretation (write after the run)

`<TO FILL: what the data shows, including limits: client network latency, single client location, Neon cold start after idle, CPU limit at 0.25 vCPU, sample size. State clearly anything that did not behave as expected.>`
