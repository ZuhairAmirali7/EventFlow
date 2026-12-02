# EventFlow architecture

Status: describes the code in this repository as of 2026-11-29. Cloud components marked *planned* have not been deployed yet
(see [ACCEPTANCE.md](ACCEPTANCE.md)). Deployment steps are in [DEPLOYMENT.md](DEPLOYMENT.md); decisions in [DECISIONS.md](DECISIONS.md).

## 1. Component diagram

```mermaid
flowchart TD
  subgraph Client
    B[Browser: React SPA]
  end
  subgraph Azure["Azure Container Apps environment cae-eventflow (Consumption)"]
    I[HTTPS ingress, target port 8080]
    subgraph Rev["Revision (0..5 replicas, 0.25 vCPU / 0.5 GiB each)"]
      C["One container, uid 10001<br/>Uvicorn x1 worker<br/>FastAPI: /api, /health<br/>static SPA from /app/static"]
    end
  end
  DB[(PostgreSQL over TLS<br/>planned: Neon free tier, Singapore)]
  LA[Log Analytics workspace log-eventflow<br/>0.5 GB/day cap]
  MON[Azure Monitor metrics]
  HUB[Docker Hub public repository]
  GH[GitHub Actions]

  B -->|HTTPS| I --> C
  C -->|SQLAlchemy pool 5 + 2| DB
  C -->|stdout JSON lines| LA
  C -.->|managed identity, Monitoring Reader, admin screen only| MON
  GH -->|ci.yml / release.yml: test, build, scan, push by digest| HUB
  HUB -->|docker.io/user/eventflow@sha256:...| I
  GH -->|OIDC login, deploy, smoke, rollback| Azure
```

## 2. Request flow

1. The browser requests `https://<fqdn>/`. Azure terminates TLS at the ingress and forwards HTTP to a replica on port 8080. With zero replicas the request waits for a cold start.
2. `ObservabilityMiddleware` (pure ASGI, `backend/app/middleware.py`) accepts a safe `X-Request-ID` or generates one, wraps the response with security headers (CSP, `X-Frame-Options: DENY`, `nosniff`, Referrer-Policy, Permissions-Policy, HSTS unless `APP_ENV=local`), records metrics and writes one JSON access-log line.
3. Routes under `/api` and `/health` are handled by routers in `backend/app/routers/`. Authenticated routes decode the Bearer JWT (`deps.py`), load the user and enforce the role (`attendee`, `organizer`, `admin`) and object ownership in the service layer.
4. Any other `GET`/`HEAD` path is handled by the SPA handler (`main.py`): an existing file under `STATIC_DIR` is returned (hashed `/assets/*` with `immutable` one-year caching, `index.html` with `no-cache`), a missing `/assets/*` file returns 404, and every other path returns `index.html` so client-side deep links work.
5. Database access uses a request-scoped session from a small pool (`pool_size=5`, `max_overflow=2`, `pool_timeout=5`, `pool_pre_ping`). Errors are returned in one envelope `{"error":{"code","message","details"}}` (`errors.py`).

## 3. Why one container

Task 14 asks for one simple web app in one image. The API and the compiled SPA are served by the same FastAPI process on `0.0.0.0:8080` (D1):

- One image, one revision, one version number. Rollback is a traffic change, not a coordinated release of two services.
- No CORS and no second ingress in production; the SPA and API share an origin (CORS is only for the Vite dev server).
- It fits the mandatory 0.25 vCPU / 0.5 GiB: one Uvicorn worker, no reverse proxy sidecar. The SPA files are tiny static assets served with long cache headers.
- Trade-off: static assets consume replica CPU. A CDN or Static Web App would offload them, but would add services the task does not need.

## 4. Data model

Generated from `backend/app/models.py` (Alembic migration `0001_initial`). Money is integer minor units, timestamps are timezone-aware UTC, enums are `CHECK` constraints on string columns.

```mermaid
erDiagram
  users ||--o{ events : "organizes"
  users ||--o{ bookings : "places"
  events ||--|{ ticket_tiers : "has"
  events ||--o{ bookings : "receives"
  bookings ||--|{ booking_items : "contains"
  ticket_tiers ||--o{ booking_items : "sold as"
  bookings ||--o| check_ins : "redeemed by"
  events ||--o{ check_ins : "scoped to"
  users ||--o{ activity_log : "acts"
  events ||--o{ activity_log : "relates to"

  users {
    int id PK
    string email UK
    string name
    string password_hash "argon2id"
    string role "attendee|organizer|admin"
    timestamptz created_at
  }
  events {
    int id PK
    string slug UK
    int organizer_id FK
    string title
    string category "8 values"
    string venue
    string city
    timestamptz starts_at
    timestamptz ends_at "CHECK ends_at > starts_at"
    string image_url
    string status "draft|published|cancelled"
  }
  ticket_tiers {
    int id PK
    int event_id FK
    string name
    int price_cents "CHECK >= 0"
    int capacity "CHECK >= 0"
    int sold "CHECK 0 <= sold <= capacity"
    int max_per_order "CHECK 1..10"
    int sort_order
  }
  bookings {
    int id PK
    string reference UK "EF-XXXXXX"
    int user_id FK
    int event_id FK
    string idempotency_key "UK with user_id"
    string request_hash "sha256 of canonical body"
    string status "confirmed|cancelled"
    string payment_status "simulated_paid|refunded|failed"
    string ticket_token UK "opaque, QR content"
    int subtotal_cents
    int fee_cents
    int total_cents
    timestamptz checked_in_at
    int checked_in_by FK
    timestamptz cancelled_at
    timestamptz created_at
  }
  booking_items {
    int id PK
    int booking_id FK
    int tier_id FK
    int quantity "CHECK > 0"
    int unit_price_cents
    int subtotal_cents
  }
  check_ins {
    int id PK
    int booking_id FK,UK
    int event_id FK
    int checked_in_by FK
    timestamptz created_at
  }
  activity_log {
    bigint id PK
    string action
    int actor_id FK
    string actor_role
    string entity_type
    string entity_id
    int event_id FK
    string summary
    timestamptz created_at
  }
```

Indexes: `events(status, starts_at)`, `events(organizer_id)`, `ticket_tiers(event_id)`, `bookings(user_id, created_at)`, `bookings(event_id)`, `booking_items(booking_id)`, `booking_items(tier_id)`, `check_ins(event_id)`, `activity_log(created_at)`, `activity_log(event_id)`, plus unique indexes on `users.email`, `events.slug`, `bookings.reference`, `bookings.ticket_token`, `bookings(user_id, idempotency_key)` and `check_ins.booking_id`.

## 5. Inventory, idempotency and check-in concurrency

Several replicas (and several threads inside one replica) can handle requests for the same tier at the same moment. The design does not rely on in-process locks, so it stays correct across replicas. The database is the single arbiter.

### 5.1 Inventory (no overselling)

`ticket_tiers.sold` is a counter updated by one conditional statement per tier (`services/booking_service.py`):

```sql
UPDATE ticket_tiers
   SET sold = sold + :q
 WHERE id = :tier_id AND event_id = :event_id AND sold + :q <= capacity
RETURNING id;
```

- Zero rows returned means the tier cannot satisfy the request: the transaction is rolled back and the API answers `409 SOLD_OUT` with `{tier_id, remaining}`.
- PostgreSQL row-locks the tier row for the duration of the transaction, so concurrent updates serialize; the second statement re-evaluates the `WHERE` clause against the committed value.
- Tiers of one order are updated in ascending id order, so two orders touching the same tiers cannot deadlock.
- A table-level `CHECK (sold >= 0 AND sold <= capacity)` is a second line of defence (D4).
- The booking row and its items are inserted in the same transaction; commit happens once, after the activity record.
- The simulated payment outcome is decided before any inventory is touched, so a simulated payment failure (`402 PAYMENT_FAILED`) consumes nothing.

### 5.2 Idempotency

`bookings` has `UNIQUE (user_id, idempotency_key)` and stores a SHA-256 of the canonical request (event, merged tier quantities, payment simulation flag). The `Idempotency-Key` header is required (8 to 128 characters).

1. Look up `(user_id, key)`. Found with the same hash: return the original booking (`200`; first call is `201`). Found with a different hash: `409 CONFLICT`.
2. Not found: run the transaction in 5.1. If a concurrent request with the same key committed first, the `INSERT` violates the unique constraint; the loser rolls back (releasing its inventory increment), re-reads the winner's booking and returns it.
3. A collision on the random reference or ticket token is retried (up to 6 attempts) with fresh values.

### 5.3 Cancellation (inventory restored exactly once)

```sql
UPDATE bookings
   SET status = 'cancelled', payment_status = 'simulated_refunded', cancelled_at = :now
 WHERE id = :id AND status = 'confirmed' AND checked_in_at IS NULL
RETURNING id;
-- only the request that got a row back then runs, per tier in id order:
UPDATE ticket_tiers SET sold = sold - :qty WHERE id = :tier_id;
```

A request that loses the race re-reads the row: already cancelled returns `200` unchanged (idempotent); checked in returns `409 INVALID_STATE`. Non-privileged users may cancel only more than 24 hours before the event starts.

### 5.4 Check-in (single use)

```sql
UPDATE bookings
   SET checked_in_at = :now, checked_in_by = :user
 WHERE id = :id AND checked_in_at IS NULL AND status = 'confirmed'
RETURNING id;
```

The winner then inserts a `check_ins` row (unique on `booking_id`). Losers get `409 ALREADY_CHECKED_IN` (with the first `checked_in_at`) or `409 INVALID_STATE` if cancelled. Ownership is checked first: a ticket for another organizer's event returns `403`, an unknown token `404`.

### 5.5 Verification

Local tests in `backend/tests/test_concurrency.py` (PostgreSQL, run 2026-11-29 in the build sandbox, all passing):

| Test | Result asserted |
|---|---|
| 30 parallel bookings on a capacity-5 tier | exactly 5 successes, 25 `SOLD_OUT`, `sold == 5` |
| 10 parallel check-ins of one ticket | exactly 1 success |
| 10 parallel cancels of one booking | inventory restored once |
| 10 identical idempotent requests | 1 booking |
| parallel cancel vs check-in | never both |

These ran against one process with threads, not against several Azure replicas. The same SQL semantics apply across replicas because the arbiter is the database; the cloud run (`booking-burst.js`) is still to be executed (see [PERFORMANCE.md](PERFORMANCE.md)).

## 6. Scaling and statelessness

- Replicas hold no durable state: bookings, users and activity live in PostgreSQL; sessions are stateless JWTs; no file is written (the container filesystem is read-only in compose and CI; only `/tmp` is writable).
- Scale rule (Bicep `main.bicep`): HTTP concurrency, 10 concurrent requests per replica, min 0, max 5, each replica 0.25 vCPU / 0.5 GiB. Scale-out timing depends on Azure's polling; scale-in to zero takes a cooldown. Neither is instantaneous and neither has been measured yet.
- Per-replica in-memory state exists in two places by design and is labelled instance-local: the login rate limiter (`security.py`, 10 attempts per minute per IP+e-mail) and the request metrics shown on the admin screen (`metrics.py`, last 2000 latencies).
- Connection budget: each replica may open at most 7 database connections (5 + 2 overflow). At the maximum of 5 replicas that is 35 connections; check the database tier's connection limit.
- Cold start: min replicas 0 means the first request after idle waits for container start, application import and the first database connection.

## 7. Revisions and migrations

- Revision mode is `Single` for the baseline and `Multiple` for the canary exercise (`revisionMode` Bicep parameter, `scripts/canary.sh`). Traffic is split between named revisions; rollback sets 100% back to the previous revision without rebuilding.
- Both revisions share one database, so schema changes must be backwards compatible (add columns/tables first, remove later).
- Migrations are a controlled step (D6): `python -m app.migrate` (Alembic `upgrade head`) run from a workstation or a manually started Container Apps Job using the same image, never on every replica. `RUN_MIGRATIONS_ON_START` is honoured only when `APP_ENV` is `local` or `test`.
- Seeding (`python -m app.seed`) is deterministic and idempotent, for demo data only; seeding on start is ignored in `production`.

## 8. Observability

Logs: one JSON object per line on stdout (`backend/app/logging.py`), collected by Container Apps into `ContainerAppConsoleLogs_CL` when Log Analytics is enabled.

| Field | Meaning |
|---|---|
| `ts` | UTC timestamp with milliseconds |
| `level` | `INFO` for normal requests, `ERROR` for status >= 500 |
| `msg` | `request`, `eventflow starting`, `migrations applied on start`, warnings |
| `request_id` | echoed or generated `X-Request-ID` |
| `method`, `route` | HTTP method and the route template (for example `/api/events/{id_or_slug}`), `unmatched` for no match |
| `status`, `duration_ms` | response status and handler time |
| `revision`, `replica` | `CONTAINER_APP_REVISION`, `CONTAINER_APP_REPLICA_NAME` |
| `version` | application version (startup line) |
| `exc_type`, `exc_where` | on exceptions: type and last three `file:line` frames only; no message, no locals |

Query strings, request bodies, tokens, passwords and e-mail addresses are not logged. Raw URLs are replaced by route templates.

Metrics: the admin endpoint `/api/admin/operations` returns instance-local request counts, status histogram and p50/p95/p99 over the last 2000 requests, process RSS/CPU/threads, and DB pool state. If `AZURE_METRICS_RESOURCE_ID` is set and the app has a managed identity with Monitoring Reader on itself, it also fetches Azure Monitor metrics (`Replicas`, `UsageNanoCores`, `WorkingSetBytes`, `Requests`), cached for 60 s; otherwise it reports `configured: false` and a portal hint. The admin screen polls every 10 s only while the tab is visible and not paused, because polling keeps a replica alive and defeats scale-to-zero.

Probes (Bicep): startup and liveness call `/health/live` (never touches the database); readiness calls `/health/ready` (`SELECT 1` with a 2 s statement timeout, `503` if it fails). The image also has a Docker `HEALTHCHECK` on `/health/live`.

## 9. Decisions summary

| # | Decision | Where |
|---|---|---|
| D1 | One container serves API and SPA, one Uvicorn worker, port 8080 | `Dockerfile`, `backend/app/main.py` |
| D2 | PostgreSQL with SQLAlchemy 2 + Alembic; SQLite only for single-instance local use | `backend/app/db.py` |
| D3 | Bearer JWT (HS256, 60 min) in `sessionStorage`, no cookies, therefore no CSRF surface | `backend/app/security.py`, `frontend/src/lib/api.ts` |
| D4 | `sold` counter plus `CHECK (sold <= capacity)` | `models.py` |
| D5 | Idempotency unique per (user, key) with request hash | `booking_service.py` |
| D6 | Migrations as a separate controlled step | `app/migrate.py`, `DEPLOYMENT.md` section 8 |
| D7 | Payments always simulated and labelled | UI, API, CSV |
| D8 | Parameterised base images (sandbox could not reach registries) | `Dockerfile` |
| D9 | Database: the lead and student chose Neon free-tier Postgres (Singapore) over TLS, a public endpoint protected by TLS and a password, not private networking. `DECISIONS.md` still lists D9 as pending and should be updated | [SECURITY.md](SECURITY.md) |
