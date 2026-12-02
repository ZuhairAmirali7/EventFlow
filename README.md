# EventFlow

Event discovery, ticket reservation and organizer operations, packaged as one Docker image for Azure Container Apps.
University Cloud Computing final project, **Task 14: Docker + Azure Container Apps**.

![EventFlow home page (desktop, 1440 px)](docs/evidence/ui/home-desktop.png)

> **Status (2026-11-29).** The application, tests, Docker image and infrastructure code are complete and were verified
> locally in a build sandbox. The cloud side (Docker Hub push, Azure Container Apps deployment, autoscaling run, logs)
> is **implementation-ready and NOT YET EXECUTED**. No public URL, registry digest or cloud measurement exists yet.
> See [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) for the requirement-by-requirement status.

> **Simulated payments.** EventFlow never collects card data and never moves money. Checkout is a simulation
> (`payment_status` is `simulated_paid` / `simulated_refunded` / `simulated_failed`), labelled as such in the UI, the API and
> the CSV export. Revenue figures on the organizer dashboard are simulated. Seed data (events, users, bookings) is
> synthetic demo data.

## Features

Attendee
- Search and filter events (text, category, date range, upcoming), sort by date or price, real API-backed results with loading and empty states.
- Event page with ticket tiers, live remaining availability, quantity limits and a price breakdown (5% simulated service fee).
- Simulated checkout with an idempotency key (double submits return the same booking), booking confirmation, printable ticket with a QR code that encodes only an opaque token.
- Booking history and cancellation (more than 24 h before the event; inventory is restored exactly once).

Organizer / admin
- Dashboard from real database aggregates: tickets sold, simulated revenue, sell-through, bookings trend (7/30/90 days), upcoming events, recent activity.
- Event editor (create, edit, publish, unpublish), tier inventory management (capacity cannot drop below tickets already sold).
- Booking list with search and filters, masked attendee e-mail, cancel/refund (simulated).
- QR or manual-token check-in with single-use, ownership-checked redemption.
- Safe CSV export (formula-injection neutralised) and an activity log.
- Admin "Cloud operations" screen: version, revision, replica, uptime, instance-local request and latency metrics, database pool, and Azure metrics when configured.

Platform
- Single container: FastAPI serves the API and the compiled React app on port 8080, one Uvicorn worker, non-root.
- PostgreSQL with Alembic migrations, a CHECK constraint (`sold <= capacity`) and atomic conditional inventory updates.
- Structured JSON logs, `/health/live`, `/health/ready`, `/api/system/info`.
- Bicep for Container Apps (Consumption, 0.25 vCPU / 0.5 GiB, min replicas 0, HTTP concurrency scale rule, probes, Log Analytics, alert), GitHub Actions CI and release workflows, k6 load tests.

## Architecture

```mermaid
flowchart LR
  U[Browser] -->|HTTPS| I[Azure Container Apps ingress]
  I --> R[Replica 0..5: one container<br/>FastAPI + compiled React SPA]
  R -->|TLS| DB[(PostgreSQL)]
  R -->|stdout JSON logs| L[Log Analytics]
  GH[GitHub Actions] -->|test, build, scan, push| H[Docker Hub public repo]
  H -->|image by digest| I
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router; recharts and the QR scanner are lazy-loaded |
| Backend | Python 3.12, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, psycopg 3, PyJWT, argon2-cffi |
| Database | PostgreSQL 16 (local compose); Neon free-tier Postgres is the planned cloud database |
| Packaging | Multi-stage Dockerfile (Node build stage, Python deps stage, slim runtime stage) |
| Cloud | Azure Container Apps (Consumption), Azure Monitor / Log Analytics, Bicep, Azure CLI |
| CI/CD | GitHub Actions (lint, tests, Docker build and smoke, Trivy, gitleaks; release with OIDC) |
| Load testing | k6 |

## Quick start (Docker Compose)

Prerequisites: Docker with Compose v2, `curl`.

```bash
cp .env.example .env
# Edit .env: set JWT_SECRET (>= 32 random chars), POSTGRES_PASSWORD (and the same password inside DATABASE_URL),
# and SEED_DEMO_PASSWORD (the password given to the seeded demo accounts).
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # a suitable JWT_SECRET
scripts/local-up.sh
```

`scripts/local-up.sh` builds the image, starts PostgreSQL, runs migrations, seeds demo data, starts the app and waits for
`/health/ready`. Then open <http://localhost:8080>. The `app` service runs with the Azure limits (0.25 vCPU, 512 MiB), a
non-root user, a read-only root filesystem and all capabilities dropped.

Demo accounts (created by the seed; the password is the `SEED_DEMO_PASSWORD` you set, it is not documented anywhere):
`attendee@eventflow.demo`, `organizer@eventflow.demo`, `organizer2@eventflow.demo`, `admin@eventflow.demo`.

```bash
curl -fsS http://localhost:8080/health/live
curl -fsS http://localhost:8080/api/system/info
docker compose logs -f app          # structured JSON logs
docker compose down                 # add -v to also delete the database volume
```

## Development mode

Backend (needs a PostgreSQL reachable through `DATABASE_URL`, for example the compose `db` service: `docker compose up -d db`):

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://eventflow:<password>@localhost:5432/eventflow
.venv/bin/python -m app.migrate
SEED_DEMO_PASSWORD='<choose one>' .venv/bin/python -m app.seed
APP_ENV=local .venv/bin/uvicorn app.main:app --port 8080 --reload
```

Frontend (Vite dev server on port 5173, proxies `/api` and `/health` to `http://localhost:8080`):

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>. API documentation is served at <http://localhost:8080/api/docs>.

## Configuration

The backend reads these environment variables (`backend/app/config.py`). Docker Compose additionally reads the three `POSTGRES_*` variables for the `db` container.

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | local `eventflow` DB | SQLAlchemy URL. `postgres://` and `postgresql://` are normalised to `postgresql+psycopg://`. Use `?sslmode=require` for a cloud database. Secret |
| `JWT_SECRET` | insecure dev value | HS256 signing key. **Required, at least 32 characters, whenever `APP_ENV` is not `local`**; the app refuses to start otherwise. Secret |
| `JWT_TTL_SECONDS` | `3600` | Access-token lifetime |
| `APP_ENV` | `local` | `local`, `test`, `demo` or `production`. HSTS is sent unless `local` |
| `APP_VERSION` | `0.1.0` | Reported by `/api/system/info` and logs (the image also sets it from a build arg) |
| `CONTAINER_APP_REVISION` | `local` | Revision name; set automatically by Azure Container Apps |
| `CONTAINER_APP_REPLICA_NAME` | hostname | Replica name; set automatically by Azure Container Apps |
| `STATIC_DIR` | `/app/static` | Compiled SPA directory (set by the image; served only if it exists) |
| `RUN_MIGRATIONS_ON_START` | `false` | Honoured only for `APP_ENV` `local` or `test`. Cloud migrations are a separate step |
| `SEED_ON_START` | `false` | Seed on boot (needs `SEED_DEMO_PASSWORD`; ignored in `production`) |
| `SEED_DEMO_PASSWORD` | unset | Password for seeded demo accounts. Secret |
| `LOG_LEVEL` | `INFO` | Python log level |
| `CORS_ORIGINS` | empty | Comma-separated origins; only needed when the SPA runs on another origin (dev) |
| `AZURE_METRICS_RESOURCE_ID` | unset | ARM resource id of the container app; enables the managed-identity Azure metrics panel |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | none | Compose only (`db` container); keep in sync with `DATABASE_URL` |

Never commit `.env`. `.env.example` contains placeholders only.

## Testing

```bash
# Backend: 68 tests incl. concurrency (needs PostgreSQL; the suite uses the eventflow_test database)
cd backend && .venv/bin/ruff check . && .venv/bin/python -m pytest

# Frontend: 51 tests
cd frontend && npm run lint && npm run typecheck && npm test && npm run build

# Load tests (cloud only, against your own URL; see load-tests/README.md)
k6 run -e BASE_URL=https://<your-fqdn> load-tests/smoke.js

# Smoke test a running instance
scripts/smoke.sh http://localhost:8080
```

Measured locally on 2026-11-29 in the build sandbox: 68 backend tests and 51 frontend tests passed; ruff, eslint, typecheck and the production build were clean. Evidence and caveats: [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md).

## Building the image

```bash
docker build -t eventflow:v0.1 --build-arg APP_VERSION=0.1.0 --build-arg GIT_SHA=$(git rev-parse --short HEAD) .
docker run --rm -p 8080:8080 --env-file .env eventflow:v0.1
```

Azure Container Apps Consumption runs `linux/amd64`. **On Apple Silicon or other ARM machines build for amd64 explicitly:**

```bash
docker buildx build --platform linux/amd64 -t <dockerhub-user>/eventflow:0.1.0 --push .
docker buildx imagetools inspect <dockerhub-user>/eventflow:0.1.0     # record the digest
```

The base images are the build args `NODE_IMAGE` and `PYTHON_IMAGE` (defaults `node:22.12-alpine`, `python:3.12-slim-bookworm`).
Note: the local build recorded in this repository used locally assembled stand-in base images because the build sandbox could not reach any container registry; the size of the official-base image is still to be measured (see [docs/PERFORMANCE.md](docs/PERFORMANCE.md)).

## Deployment

Pushing to Docker Hub, the Azure CLI baseline, the Bicep deployment, database options, canary/rollback, CI/CD with OIDC, logs and KQL are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). It is a runbook and has not been executed yet. Cost control and cleanup: [docs/COST.md](docs/COST.md).

## Project structure

```text
backend/        FastAPI app (app/), Alembic migrations (alembic/), tests (tests/)
frontend/       React + TypeScript SPA (src/), vitest tests (src/test/)
infra/          Bicep: main.bicep (app, environment, logs, probes, alert), postgres.bicep (optional), budget.bicep
scripts/        local-up, smoke, deploy-azure(-cli-baseline), canary, evidence-capture, cleanup-azure, create-oidc-identity
load-tests/     k6 scripts (smoke, scale-read, booking-burst) and replica-spread.py
.github/workflows/  ci.yml, release.yml
docs/           Architecture, security, performance, cost, demo, presentation, report, acceptance, evidence/
Dockerfile  docker-compose.yml  .dockerignore  .env.example
```

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| App exits at start with a `JWT_SECRET` error | `APP_ENV` is not `local` and the secret is missing, default or shorter than 32 characters. Set a long random value |
| `scripts/local-up.sh` stops after creating `.env` | Expected on first run: edit the placeholder secrets, then run it again |
| Compose says a variable is required | `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB` must be set in `.env` |
| `/health/ready` returns 503 | The database is unreachable (check `DATABASE_URL`, host `db` only works inside compose; cloud URLs need `sslmode=require`). `/health/live` stays 200 by design |
| Seed refuses to run | `SEED_DEMO_PASSWORD` is not set |
| Login returns 429 | More than 10 attempts per minute for the same IP and e-mail; wait for `Retry-After` |
| Page loads but shows API errors in dev mode | The backend is not running on port 8080 (the Vite proxy target) |
| `exec format error` on Azure | The image was built for arm64. Rebuild with `--platform linux/amd64` |
| First request after idle is slow on Azure | Scale-from-zero cold start (min replicas 0) |
| Port 5432 or 8080 already in use | Stop the other service or change the published port in `docker-compose.yml` |

## Documentation index

| Document | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, data model, concurrency design, scaling, observability |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Docker Hub, Azure CLI/Bicep, database, canary, CI/CD runbook |
| [docs/SECURITY.md](docs/SECURITY.md) | Threat model, controls, residual risks |
| [docs/PERFORMANCE.md](docs/PERFORMANCE.md) | k6 methodology, local baseline, result tables to fill |
| [docs/COST.md](docs/COST.md) | Cost model, free grant, budget, cleanup |
| [docs/DEMO.md](docs/DEMO.md) | Live demo runbook and backup plans |
| [docs/PRESENTATION.md](docs/PRESENTATION.md) | 12-slide outline and speaker notes |
| [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md) | Full project report |
| [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) | Requirement matrix with status and evidence |
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | API shapes and rules |
| [docs/DECISIONS.md](docs/DECISIONS.md), [docs/PROGRESS.md](docs/PROGRESS.md) | Decision log and progress |
| [docs/MASTER_PLAN.md](docs/MASTER_PLAN.md) | Original specification |
| [load-tests/README.md](load-tests/README.md), [backend/README.md](backend/README.md) | Load test and backend notes |

This is a student project. It is not production-certified.
