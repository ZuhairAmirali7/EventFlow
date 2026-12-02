# EventFlow acceptance matrix

Last updated: 2026-11-29. Rules: **PASS** needs an executed check and evidence; **IMPLEMENTATION-READY** means code/config exists and was validated statically but not executed against the real service; **NOT RUN** means not yet executed; **BLOCKED** means an external dependency prevents it; **FAIL** means executed and failed. Nothing in the cloud has been executed yet: the only Azure resource is the empty resource group `rg-eventflow` (Southeast Asia, tags `project=eventflow`, `environment=demo`).

Verification environment for all PASS rows: the build sandbox (local), 2026-11-29. The sandbox could not reach any container registry, so Docker rows were verified with **locally assembled stand-in base images** (Ubuntu 24.04 with Python 3.12 / Node 22), not the official `python:3.12-slim-bookworm` / `node:22.12-alpine`. Several PASS rows were verified interactively by the lead and do not yet have a saved terminal log in `docs/evidence/`; this is noted as "output not saved" and should be captured before submission.

## 1. Task 14 mandatory requirements (MASTER_PLAN section 2.2)

| Requirement | Status | Evidence path | Date | Notes |
|---|---|---|---|---|
| Dockerfile (source and explanation of stages) | PASS | `Dockerfile`; explanation in [ARCHITECTURE.md](ARCHITECTURE.md) section 3 and [PROJECT_REPORT.md](PROJECT_REPORT.md) section 4 | 2026-11-29 | Three stages (Node build, Python deps, slim runtime), non-root uid 10001, HEALTHCHECK, one Uvicorn worker on 8080 |
| Local build (build output and image listing) | PASS (stand-in caveat) | `docs/evidence/local/docker-build.log` | 2026-11-29 | Built from the repo Dockerfile with stand-in base images. Image listing and inspect: `docs/evidence/local/container-run.txt`. Official-base build and size: `<TO FILL>` |
| Local execution (running container, working localhost URL/API) | PASS (stand-in caveat) | UI screenshots `docs/evidence/ui/*.png` taken from the running app; terminal output in `docs/evidence/local/container-run.txt` | 2026-11-29 | uid 10001, read-only rootfs, cap-drop ALL, 0.25 CPU / 512 MiB; idle ~65 MiB, ~106 MiB after a booking journey; health, SPA, deep links, headers and the full API journey worked |
| Public registry (public repository, tag, digest) | NOT RUN | `<TO CAPTURE: Docker Hub page, docker buildx imagetools inspect output>` | | Needs Docker Hub account and token (user). Command in [DEPLOYMENT.md](DEPLOYMENT.md) section 3 |
| Consumption environment (resource overview / workload profile) | NOT RUN | `<TO CAPTURE: az containerapp env show, portal overview>` | | Only `rg-eventflow` exists. Bicep and CLI baseline are IMPLEMENTATION-READY |
| 0.25 vCPU / 0.5 GiB (actual revision settings) | IMPLEMENTATION-READY | `infra/main.bicep`, `scripts/deploy-azure-cli-baseline.sh`; real proof `<TO CAPTURE: az containerapp show ... resources>` | | Not deployed. `bicep build` 0 errors/warnings (static only) |
| Minimum replicas 0 (actual scale settings) | IMPLEMENTATION-READY | same as above; `<TO CAPTURE: ... properties.template.scale>` | | Not deployed |
| Public URL (HTTPS page and API response) | NOT RUN | `<TO CAPTURE: curl -i https://<fqdn>/health/live and screenshot>` | | No deployment yet |
| Logs (console/system logs with a test request or startup event) | NOT RUN | `<TO CAPTURE: az containerapp logs show output>` | | Local JSON log format implemented (see section 3, Monitoring); no Azure logs exist |

## 2. Product features (MASTER_PLAN section 6)

| Requirement | Status | Evidence path | Date | Notes |
|---|---|---|---|---|
| Event discovery, details, reservation, simulated checkout, confirmation with QR, booking history | PASS | `backend/tests/` (68 tests), `frontend/src/test/`, `docs/evidence/ui/home-*.png`, `event-*.png`; local end-to-end journey | 2026-11-29 | Payment is simulated and labelled |
| Idempotent checkout (duplicate submit returns same booking) | PASS | `backend/tests/test_concurrency.py`, local journey | 2026-11-29 | Replay returns the same reference |
| Organizer dashboard, event editor, tiers, bookings, check-in, CSV, activity | PASS | `docs/evidence/ui/organizer-*.png`, backend tests | 2026-11-29 | Screenshots only at desktop width for organizer pages. Dashboard revenue is simulated |
| Roles and ownership enforced server-side | PASS | `backend/tests/test_organizer.py`, `test_bookings.py`; local journey (foreign organizer check-in 403, attendee on admin ops 403) | 2026-11-29 | |
| Admin cloud operations screen | PASS (app metrics) / IMPLEMENTATION-READY (Azure metrics) | `frontend/src/pages/admin/Operations.tsx`, `backend/app/routers/admin.py`, `services/azure_metrics.py` | 2026-11-29 | Azure metrics need managed identity and `AZURE_METRICS_RESOURCE_ID` on a deployed app; no operations screenshot saved yet: `<TO CAPTURE>` |
| Responsive UI at 390 / 768 / 1440 px | PASS (partial) | `docs/evidence/ui/home-{mobile,tablet,desktop}.png`, `event-{mobile,tablet,desktop}.png` | 2026-11-29 | Organizer pages captured at desktop only; headless Chromium, no console errors |

## 3. Advanced cloud features (MASTER_PLAN section 9)

| Requirement | Status | Evidence path | Date | Notes |
|---|---|---|---|---|
| 9.1 Autoscaling and load testing | IMPLEMENTATION-READY | `infra/main.bicep` (HTTP rule 10, min 0, max 5), `load-tests/*.js`, `load-tests/README.md`; cloud results `<TO CAPTURE>` | 2026-11-29 | `k6 inspect` and mock-server runs passed; **no run against Azure**; no scale-out or scale-in evidence. See [PERFORMANCE.md](PERFORMANCE.md) |
| 9.2 CI/CD (GitHub Actions, OIDC, approval, smoke, rollback) | IMPLEMENTATION-READY | `.github/workflows/ci.yml`, `release.yml`, `scripts/create-oidc-identity.sh` | 2026-11-29 | `actionlint` and `yamllint` passed; **no workflow has run**, no OIDC identity exists. Run links `<TO CAPTURE>` |
| 9.3 Revisions, traffic splitting, rollback | IMPLEMENTATION-READY | `scripts/canary.sh`, `infra/main.bicep` (`revisionMode`) | 2026-11-29 | `shellcheck` passed; flags unverified against the installed `az`; not executed |
| 9.4 Persistent cloud database | NOT RUN | `<TO CAPTURE: Neon project (sanitised), migration job output, persistence test>` | | Neon free-tier project `eventflow` (AWS ap-southeast-1 Singapore) provisioned on 2026-11-29; schema not migrated yet. Local PostgreSQL migration and seed PASS (compose and pytest). No backup/restore tested; no claim made |
| 9.5 Monitoring, dashboard, alerts | IMPLEMENTATION-READY | Structured JSON logs `backend/app/logging.py`, `middleware.py` (PASS locally); `infra/main.bicep` (Log Analytics, alert, action group) | 2026-11-29 | Alert metric/dimension names unverified in the portal; no alert triggered; no KQL results: `<TO CAPTURE>` |
| 9.6 Health checks and self-healing | IMPLEMENTATION-READY | `backend/app/routers/health.py` (PASS locally: live 200, ready 200 with DB), probes in `infra/main.bicep` | 2026-11-29 | Probe behaviour and replica replacement on Azure NOT RUN; no failure demo built or run |
| 9.7 Security and image scanning | PASS (controls) / NOT RUN (scans) | [SECURITY.md](SECURITY.md); `backend/tests/` | 2026-11-29 | Trivy, gitleaks: **NOT RUN** (no Trivy in sandbox, no registry access). No dependency audit |
| 9.8 Cost optimization and governance | IMPLEMENTATION-READY | [COST.md](COST.md), `infra/budget.bicep` | 2026-11-29 | Model only; rates are placeholders; budget ($10, 50/80/100%) not created; no measured cost |
| 9.9 Infrastructure as Code | PASS (static) / NOT RUN (deploy) | `infra/*.bicep`, `infra/main.parameters.example.json` | 2026-11-29 | `bicep build` 0 errors/warnings. `az deployment ... what-if` and deployment NOT RUN |

## 4. Test areas (MASTER_PLAN section 10)

| Area | Status | Evidence path | Date | Notes |
|---|---|---|---|---|
| Unit (pricing, validation, inventory rules, auth helpers) | PASS | `backend/tests/test_unit.py`; `frontend/src/test/*.test.ts*` | 2026-11-29 | 68 backend and 51 frontend tests passed in total; ruff, eslint, typecheck, build clean. Output: `docs/evidence/local/backend-tests.txt`, `frontend-tests.txt` |
| Integration (migrations, booking, cancel, idempotency, check-in, ownership) | PASS | `backend/tests/test_bookings.py`, `test_organizer.py`, `test_auth_events.py`, `test_platform.py` | 2026-11-29 | PostgreSQL in the sandbox; the suite runs the Alembic migrations |
| Concurrency (last tickets, duplicate booking/check-in) | PASS (single process, threads) | `backend/tests/test_concurrency.py` | 2026-11-29 | 30 parallel bookings on capacity 5: 5 succeed, 25 `SOLD_OUT`; 10 parallel check-ins: 1; 10 parallel cancels: inventory restored once; 10 identical idempotent requests: 1 booking. Multi-replica cloud run NOT RUN |
| UI (search, filters, checkout, ticket, CRUD, reports, errors, mobile) | PASS (component tests) / NOT RUN (browser automation suite) | `frontend/src/test/`, `docs/evidence/ui/` | 2026-11-29 | No end-to-end browser test suite committed; screenshots were captured manually with headless Chromium |
| Container (clean build, local run, health, resources, no embedded secrets) | PASS (stand-in caveat) | `docs/evidence/local/docker-build.log` | 2026-11-29 | `.dockerignore` excludes `.env*`; no image secret scan run; official-base build NOT RUN |
| Cloud (HTTPS, revision config, logs, DB persistence, monitoring) | NOT RUN | | | See section 1 and 3 |
| Reliability (probes, rollback, post-deploy smoke) | IMPLEMENTATION-READY | `scripts/smoke.sh`, `scripts/canary.sh`, `release.yml` | 2026-11-29 | Static validation only |
| Performance (k6, scaling evidence) | NOT RUN | `load-tests/` | | Local container baseline recorded in [PERFORMANCE.md](PERFORMANCE.md) section 2 |
| Security (roles, input handling, secret scan, image scan) | PASS (roles, input) / NOT RUN (scans) | `backend/tests/`, [SECURITY.md](SECURITY.md) | 2026-11-29 | |
| Accessibility (keyboard, focus, contrast, labels) | NOT RUN | | | Semantic labels, focus styles and reduced-motion support were built into the UI, but no audit (axe/Lighthouse/keyboard walkthrough) has been performed or saved |

## 5. Documentation deliverables (MASTER_PLAN section 13)

| Deliverable | Status | Path | Date |
|---|---|---|---|
| README, ARCHITECTURE, DEPLOYMENT, SECURITY, PERFORMANCE, COST, DEMO, PRESENTATION, PROJECT_REPORT, ACCEPTANCE, PROGRESS, DECISIONS | PASS (written) | `README.md`, `docs/*.md` | 2026-11-29 |
| Presentation deck (actual slides) | NOT RUN | outline only in [PRESENTATION.md](PRESENTATION.md) | |
| Sanitised cloud evidence folder `docs/evidence/azure/` | NOT RUN | produced by `scripts/evidence-capture.sh` after deployment | |

## 6. Summary

PASS items are local only. Every cloud-dependent requirement, including all of Task 14's registry, Azure and log proofs, remains NOT RUN or IMPLEMENTATION-READY. Do not report Task 14 as complete until rows 4 to 9 of section 1 have real evidence.
