# EventFlow backend

FastAPI + SQLAlchemy 2 + PostgreSQL. Contract: `../docs/API_CONTRACT.md`. OpenAPI: `/api/docs`, `/api/openapi.json`.

## Setup
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://eventflow:eventflow@localhost:5432/eventflow
```

## Commands
```bash
.venv/bin/ruff check .                                   # lint
.venv/bin/python -m pytest                               # tests (uses DB eventflow_test; runs the Alembic migrations itself)
.venv/bin/python -m app.migrate                          # alembic upgrade head
SEED_DEMO_PASSWORD='LocalDemo!2026' .venv/bin/python -m app.seed          # idempotent; add --reset to recreate
APP_ENV=local .venv/bin/uvicorn app.main:app --port 8080 --reload         # local dev
```

## Production start command (single worker, 0.25 vCPU / 0.5 GiB)
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8080 --workers 1 --proxy-headers --forwarded-allow-ips='*' --no-access-log
```
The app does its own structured JSON access logging (`--no-access-log` avoids duplicates). Run migrations as a separate step (`python -m app.migrate`) before rolling out a revision.

## Environment variables
| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | local eventflow DB | `postgresql+psycopg://...` (`postgres://` / `postgresql://` are normalised) |
| `JWT_SECRET` | dev value (local only) | **Required (>= 32 chars) when `APP_ENV` != local**; the app refuses to start otherwise |
| `APP_ENV` | `local` | `local`, `test`, `demo`, `production` (HSTS is sent unless `local`) |
| `APP_VERSION`, `CONTAINER_APP_REVISION`, `CONTAINER_APP_REPLICA_NAME` | `0.1.0`, `local`, hostname | shown in `/api/system/info` and logs |
| `STATIC_DIR` | `/app/static` | compiled SPA; served only if the directory exists |
| `RUN_MIGRATIONS_ON_START` | false | honoured only for `APP_ENV` local/test |
| `SEED_ON_START`, `SEED_DEMO_PASSWORD` | false, unset | seeding on start is ignored in production |
| `LOG_LEVEL` | INFO | |
| `CORS_ORIGINS` | empty | comma separated, local dev only (e.g. `http://localhost:5173`) |
| `AZURE_METRICS_RESOURCE_ID` | unset | full ARM resource id of the Container App; enables the managed-identity metrics fetch (uses `IDENTITY_ENDPOINT` / `IDENTITY_HEADER`, set automatically by Azure Container Apps). Needs the `Monitoring Reader` role on that resource |

## Design notes
- Inventory: `UPDATE ticket_tiers SET sold = sold + :q WHERE id=:id AND event_id=:eid AND sold + :q <= capacity` in a single transaction, plus a DB CHECK. Cancel/check-in are conditional single-row UPDATEs, so concurrent retries are exactly-once.
- Event ownership: a foreign organizer gets **404** for event management routes and drafts (existence not leaked); check-in of a foreign ticket is **403**; foreign bookings are **404**.
- Login rate limit and metrics are in-process (per replica).
