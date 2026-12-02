# EventFlow: project report

Course: Cloud Computing, final project. Task 14: Containers with Docker and Azure Container Apps.
Report status date: 2026-11-29.

**Reading guide.** This report separates what was built and measured locally (sections 5 to 8) from what is still pending in the cloud. Cloud results are `<TO FILL>` placeholders; no cloud number, URL, digest or screenshot has been invented. The per-requirement status is in [ACCEPTANCE.md](ACCEPTANCE.md).

## 1. Objective

Task 14 asks the student to (1) write a Dockerfile for a simple web app and build and run it locally, (2) push the image to a free public registry, (3) create an Azure Container Apps environment (Consumption plan) and deploy the image with 0.25 vCPU, 0.5 GiB memory and minimum replicas 0, and (4) open the public URL and inspect container logs.

The project goes beyond a hello-world app: it builds EventFlow, a small but complete event-booking product, and uses it to exercise the full container lifecycle (build, test, distribute, deploy, scale, observe, secure, release, recover, cost-control). The extra features are enhancements, not additional instructor requirements.

## 2. Business problem

Small organizers face bursty demand: very little traffic between events and a sudden rush when popular tickets are released. Fixed-capacity hosting is either idle (cost) or overloaded (failed sales). Manual inventory leads to overselling, and bookings, check-ins and reports end up in separate tools.

EventFlow addresses this with a responsive booking experience, an organizer console, transaction-safe inventory, and a containerized deployment that can run zero to five small replicas. Non-goals: real payments, ticket resale, fraud detection, native apps, Kubernetes, microservices. Payments are simulated and labelled.

## 3. Mandatory implementation (Task 14)

| Instruction | Implementation in this repository | Status |
|---|---|---|
| Dockerfile, local build and run | `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `scripts/local-up.sh` | Verified locally with stand-in base images (see 6.2) |
| Public registry | Docker Hub public repository, deploy by digest; `docs/DEPLOYMENT.md` section 3 and `release.yml` | NOT RUN: `<TO FILL: repository URL, tag, digest>` |
| Container Apps Consumption, 0.25 vCPU / 0.5 GiB, min 0 | `infra/main.bicep`, `scripts/deploy-azure-cli-baseline.sh` | IMPLEMENTATION-READY, not executed |
| Public URL and logs | HTTPS external ingress on 8080; JSON console logs | NOT RUN: `<TO FILL: https://<fqdn>>`, `<TO FILL: log excerpt>` |

Azure facts established so far: subscription "Azure for Students" ($84.04 of $100 credit remaining at the start), resource group `rg-eventflow` created in Southeast Asia with tags `project=eventflow`, `environment=demo`; nothing else is deployed. Approved budget: $10.

## 4. Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for diagrams, the ER model and the SQL patterns. Summary:

- **One container** serves the FastAPI API and the compiled React SPA on port 8080 with one Uvicorn worker. This keeps one image, one revision and one version to deploy, and it fits 0.25 vCPU / 0.5 GiB.
- **Dockerfile stages.** (1) A Node stage runs `npm ci` and builds the SPA. (2) A Python stage creates a virtual environment from the pinned `requirements.txt`. (3) The runtime stage starts from a slim Python image, copies the venv, the backend code and the compiled SPA, creates the non-root user (uid/gid 10001), keeps code read-only for that user, defines a `HEALTHCHECK` on `/health/live` and starts Uvicorn. Base images are build arguments so they can be pinned by digest.
- **Database.** PostgreSQL via SQLAlchemy 2 and Alembic. Local: a compose service. Cloud: Neon free tier (Singapore) over TLS. This is a **public endpoint protected by TLS and a password, not private networking**. An Azure PostgreSQL Flexible Server template exists as an alternative but is not part of the budgeted plan.
- **Statelessness and scale.** Replicas hold no durable state. The Bicep template sets an HTTP concurrency scale rule of 10 per replica, min 0, max 5, three probes, a Log Analytics workspace (30-day retention, 0.5 GB/day cap) and an optional 5xx alert.
- **Pipeline.** `ci.yml` (lint, tests, Docker build and smoke, Trivy, gitleaks) and `release.yml` (tag, build, push by digest, scan, approval, OIDC deploy, smoke test, rollback).

## 5. Features

Customer: search and filters, event details with tiers and live availability, price breakdown with a 5% simulated fee, simulated checkout with idempotency, booking confirmation with printable ticket and QR (opaque token only), booking history and cancellation.

Organizer and admin: dashboard (totals, trend, sell-through, upcoming events, activity), event editor with publish/unpublish, tier management that cannot drop capacity below sold tickets, booking search with masked attendee e-mail, simulated refund on cancel, single-use QR/token check-in, safe CSV export, activity log, and an admin cloud-operations screen with instance-local metrics and optional Azure metrics through a managed identity.

Data integrity: integer money, UTC timestamps, CHECK constraints, unique references and idempotency keys, atomic conditional inventory updates, idempotent cancel and check-in (see ARCHITECTURE section 5).

## 6. Testing and results

### 6.1 Automated tests (local, 2026-11-29, build sandbox)

| Suite | Result |
|---|---|
| Backend pytest (PostgreSQL) | 68 passed; ruff clean |
| Backend concurrency tests | 30 parallel bookings on a capacity-5 tier: exactly 5 successes and 25 `SOLD_OUT`; 10 parallel check-ins of one ticket: exactly 1 success; 10 parallel cancels: inventory restored once; 10 identical idempotent requests: 1 booking |
| Frontend vitest | 50 passed; lint, typecheck and production build pass |
| Frontend size | main entry chunk about 74.6 KB gzip; recharts and the QR scanner are lazy-loaded |
| Static validation of infrastructure | shellcheck, actionlint, yamllint, `bicep build` (0 errors, 0 warnings), `docker compose config`, `k6 inspect` and mock-server runs: all passed |

The concurrency tests ran in a single process with threads against PostgreSQL. They demonstrate the database-level guarantee; they are not a multi-replica cloud test.

### 6.2 Local container run (2026-11-29, stand-in base images)

The image was built from the repository Dockerfile using locally assembled stand-in base images (Ubuntu 24.04 with Python 3.12 / Node 22), because the sandbox could not reach any container registry. Consequently the size below is not the size of the official-base image.

| Measurement | Value |
|---|---|
| Image size | 323 MB on disk, 81 MB compressed content (stand-in base). Official `python:3.12-slim-bookworm` size: `<TO FILL>` |
| Runtime | uid 10001, read-only root filesystem, `--cap-drop ALL`, `--cpus 0.25`, `--memory 512m` |
| Memory | about 65 MiB idle, about 106 MiB after a booking journey (in-app RSS 132 MB) |
| Endpoints | `/health/live`, `/health/ready`, `/api/system/info`, SPA and deep links OK; CSP, `X-Frame-Options: DENY`, `nosniff`, HSTS present |
| End-to-end journey | login, book, idempotent replay returns the same reference, oversell attempt `409 SOLD_OUT`, foreign organizer check-in `403`, owner check-in OK, re-check-in `ALREADY_CHECKED_IN`, dashboard, CSV export, attendee on admin operations `403` |
| UI screenshots | `docs/evidence/ui/` (home and event at 1440, 768 and 390 px; organizer overview, bookings, check-in and event editor at desktop), headless Chromium, no console errors |

### 6.3 Cloud results (pending)

| Item | Result |
|---|---|
| Registry digest | `<TO FILL>` |
| Azure revision resources and scale settings | `<TO FILL: az containerapp show excerpt>` |
| Public URL check and console log excerpt | `<TO FILL>` |
| k6 smoke / scale / booking-burst results | `<TO FILL: see PERFORMANCE.md section 3>` |
| Observed scale-out, scale-in to zero, cold start | `<TO FILL>` |
| Revision split and rollback observations | `<TO FILL>` |
| CI/CD run links, Trivy findings | `<TO FILL>` |
| Alert test | `<TO FILL or "not performed">` |

## 7. Cost

The model in [COST.md](COST.md) uses Microsoft's published Consumption free grant (checked 2026-11-29): 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests per subscription per month. At 0.25 vCPU / 0.5 GiB that is about 200 replica-hours. An always-on single replica for 730 hours would use 657,000 vCPU-seconds and 1,314,000 GiB-seconds, so 477,000 vCPU-seconds and 954,000 GiB-seconds would exceed the grant. Prices per second were not looked up here and are left as `<TO FILL>`. The database (Neon free tier), registry (Docker Hub public) and CI (GitHub Actions on a public repository) have no direct charge. Log Analytics is capped at 0.5 GB/day. The approved budget is $10 with notifications at 50, 80 and 100% (a budget notifies; it does not stop spending). Measured cost: `<TO FILL from Cost Analysis>`. The student's older Task 9 VM disk and public IP are outside this project's resource group and cost separately.

## 8. Trade-offs

| Choice | Benefit | Cost |
|---|---|---|
| One container for SPA and API | Simple, atomic releases, no CORS | Static files use replica CPU |
| Scale to zero | No idle compute cost | Cold start on the first request; polling keeps a replica alive |
| One Uvicorn worker, small pool | Fits 0.5 GiB | Limited per-replica throughput; scale-out depends on replicas |
| Neon free tier | Zero cost, no Azure DB charge | Public endpoint, free-tier limits and idle suspend, data outside Azure |
| JWT in `sessionStorage` | No CSRF surface, simple | Readable by injected script; no revocation |
| In-memory rate limit and metrics | No extra service | Per replica, reset on restart |
| Simulated payments | No card data, no PCI scope | Not a real checkout |
| Public Docker Hub image | Task 14 needs no registry credentials in Azure | Image must contain no secrets |

## 9. Limitations

- All cloud evidence is pending; local results come from a sandbox and a stand-in base image.
- The official-base image size and a Trivy scan have not been produced.
- Concurrency tests ran in one process; multi-replica behaviour is by design (database arbitration) but not yet measured.
- Rate limiting and request metrics are instance-local.
- The database is a public TLS endpoint; there is no WAF; restore from backup has not been tested.
- Accessibility was designed in but not audited; no browser end-to-end test suite exists.
- Alert metric/dimension names and several `az containerapp` flags are unverified against the real CLI/portal.
- The student project is not production-certified.

## 10. Future work

Private database connectivity (VNet integration or Azure PostgreSQL private access), Key Vault references for secrets, a shared rate-limit store, cookie-based sessions with CSRF protection, Front Door with WAF, a sandbox payment provider, dependency audits, end-to-end browser tests with accessibility checks, a CDN for static assets, and a tested backup and restore procedure.

## 11. References

Official documentation links. They were written from memory and **not re-verified in the sandbox** (learn.microsoft.com was unreachable); confirm they resolve before submission.

- Azure Container Apps overview: https://learn.microsoft.com/azure/container-apps/overview (not re-verified in sandbox)
- Scaling: https://learn.microsoft.com/azure/container-apps/scale-app (not re-verified in sandbox)
- Revisions: https://learn.microsoft.com/azure/container-apps/revisions (not re-verified in sandbox)
- Traffic splitting: https://learn.microsoft.com/azure/container-apps/traffic-splitting (not re-verified in sandbox)
- Health probes: https://learn.microsoft.com/azure/container-apps/health-probes (not re-verified in sandbox)
- Manage secrets: https://learn.microsoft.com/azure/container-apps/manage-secrets (not re-verified in sandbox)
- Logging and monitoring: https://learn.microsoft.com/azure/container-apps/log-monitoring (not re-verified in sandbox)
- Metrics: https://learn.microsoft.com/azure/container-apps/metrics (not re-verified in sandbox)
- Billing and free grant: https://learn.microsoft.com/azure/container-apps/billing (not re-verified in sandbox). The pricing page figures quoted in section 7 were read on 2026-11-29 from Microsoft's Container Apps pricing page.
- GitHub OIDC with Azure: https://learn.microsoft.com/azure/developer/github/connect-from-azure-openid-connect (not re-verified in sandbox)
- Bicep: https://learn.microsoft.com/azure/azure-resource-manager/bicep/overview (not re-verified in sandbox)
- Docker multi-stage builds: https://docs.docker.com/build/building/multi-stage/ (not re-verified in sandbox)
- Docker buildx multi-platform: https://docs.docker.com/build/building/multi-platform/ (not re-verified in sandbox)
- k6 documentation: https://grafana.com/docs/k6/latest/ (not re-verified in sandbox)
- Trivy: https://trivy.dev/ (not re-verified in sandbox)
- FastAPI: https://fastapi.tiangolo.com/ (not re-verified in sandbox)
- OWASP CSV injection: https://owasp.org/www-community/attacks/CSV_Injection (not re-verified in sandbox)
- OWASP password storage cheat sheet (argon2id parameters): https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html (not re-verified in sandbox)
