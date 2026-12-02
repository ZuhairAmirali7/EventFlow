# Architecture decision log

| # | Date | Decision | Rationale |
|---|---|---|---|
| D1 | 2026-11-29 | Single container: FastAPI serves the API and the compiled React SPA (from `STATIC_DIR`) with 1 Uvicorn worker on `0.0.0.0:8080` | Task 14 asks for one simple web app. Fits 0.25 vCPU / 0.5 GiB. A single image keeps the revision and rollback story simple |
| D2 | 2026-11-29 | PostgreSQL (SQLAlchemy 2 + Alembic, psycopg 3). SQLite is allowed only for single-instance local runs | Atomic conditional `UPDATE ... WHERE sold + q <= capacity` gives oversell-proof inventory across replicas |
| D3 | 2026-11-29 | Bearer JWT (HS256, 60 min) stored in sessionStorage, not cookies | Avoids CSRF complexity. Trade-off: XSS could read the token, mitigated by CSP/security headers and a short expiry |
| D4 | 2026-11-29 | Inventory counter `ticket_tiers.sold` maintained transactionally, plus a DB `CHECK (sold <= capacity AND sold >= 0)` | Second line of defence against overselling |
| D5 | 2026-11-29 | Idempotency key unique per (user_id, key) with a stored request hash | Duplicate submissions return the original booking. A conflicting reuse returns 409 |
| D6 | 2026-11-29 | Migrations run as a separate controlled step (`python -m app.migrate` / a CI job), not on every replica start. `RUN_MIGRATIONS_ON_START=true` is allowed only for local/single-replica use | Plan §4: no concurrent migrations across replicas |
| D7 | 2026-11-29 | Payments are always simulated and labelled in UI, API and CSV | Non-goal: real payments |
| D8 | 2026-11-29 | Base images are parameterised with `ARG` in the Dockerfile | The build sandbox cannot reach any public registry. Real builds use official `node`/`python` images in CI or on the developer machine |
| D9 | 2026-11-29 | **Neon free-tier Postgres** (project `eventflow`, AWS ap-southeast-1 Singapore), using the direct connection with `sslmode=require`. `infra/postgres.bicep` (Azure PG Flexible B1ms) is kept as an implementation-ready alternative | The student chose $0 cost. Trade-off: the public endpoint is protected by TLS + password, there is no VNet, and the free tier suspends compute when idle (cold first query) |
| D10 | 2026-11-29 | Azure region **Southeast Asia**, resource group `rg-eventflow` (tags project=eventflow, environment=demo) and budget `budget-eventflow` of $10/month with actual-cost alerts at 50/80/100% | Closest well-supported region to Karachi, co-located with the Neon Singapore DB. The budget was approved by the student |
| D11 | 2026-11-29 | The image is built and pushed from the student's machine (Docker Desktop, `scripts/build-and-push.sh`, `linux/amd64` via buildx) | The sandbox cannot reach registries. A local build also gives genuine Task 14 'build and run locally' evidence. GitHub Actions remains implementation-ready |
