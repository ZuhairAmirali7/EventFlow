# EventFlow — Cloud Computing Final Project
## Master implementation specification for the coding agent

**Assigned task:** Task 14 — Containers with Docker and Azure Container Apps  
**Assessment:** 15/20 for meeting the mandatory requirements; instructor may award up to 35 marks for exceptional work. This is a target, not a guaranteed grade.  
**Deliverable:** A working, polished, deployed event-booking product with reproducible cloud infrastructure, measured engineering results, documentation and presentation materials.

---

## 1. Agent mission and operating rules

You are the implementation agent responsible for building EventFlow end to end. This document is an execution specification, not a request to write another plan. Inspect the repository first, identify existing work, and then implement, run, test and document the project. If the repository is empty, scaffold it. If it contains working code, preserve existing behavior unless a change is necessary and document the reason.

- Establish a baseline before optional enhancements. Commit small, independently testable changes.
- Maintain `docs/PROGRESS.md` with phase status, completed work, evidence, blockers, decisions and next steps. Maintain `docs/DECISIONS.md` for architecture decisions.
- If operating in Orca or another multi-agent harness, use available Claude, Codex, Antigravity and OpenCode subagents only where actually supported. Delegate bounded tasks (UI, backend, cloud infrastructure, QA, security and documentation); coordinate shared contracts before parallel work. Use the harness's supported wakeup/checkpoint mechanism if available; otherwise resume from the progress file. Never invent agent capabilities or claim unattended work occurred.
- The lead agent owns integration, reviews all changes, runs tests and resolves conflicts. Avoid overlapping edits to the same files.
- Do not stop at mockups, placeholder buttons, fake metrics, generated screenshots or a report. Implement real behavior and verify it. Clearly label seeded business data, simulated payments and any illustrative cloud information.
- Do not create billable resources, enable paid plans, expose private data, modify unrelated resources, or deploy externally without the user's authorization and an agreed budget. Use a dedicated project resource group. If credentials or permissions are unavailable, complete all local work and provide exact commands and an evidence checklist for the user; do not pretend deployment succeeded.
- Never commit secrets, access tokens, connection strings or real customer data. Use environment variables, secret stores and `.env.example`. Treat public container images as public source material.
- Do not sacrifice the mandatory 0.25 vCPU / 0.5 GiB / minimum zero replicas configuration to make optional features work. Optimize the app instead. Keep optional costly or risky features independently removable.

## 2. Assignment: what must be delivered

The instructor's Task 14 asks students to package a simple web application in Docker and run it on Azure Container Apps. The source is `final project task list CC.pdf`, page 5, Task 14. The four instructions are:

1. Write a Dockerfile for a simple web app, then build and run the image locally.
2. Push the image to a free public registry (Docker Hub or GitHub Container Registry).
3. Create an Azure Container Apps environment (Consumption plan) and deploy the image using 0.25 vCPU, 0.5 GiB memory and minimum replicas set to 0.
4. Open the public URL and inspect container logs.

Expected outcome: the student's own image runs on Azure Container Apps and is reachable by URL. All other features in this document are proposed enhancements, not additional instructor requirements.

### 2.1 Baseline implementation first

Build a minimal EventFlow page and working API, then create the Dockerfile and `.dockerignore`. Serve the production frontend and API from one lightweight process listening on `0.0.0.0:8080`. Add `/health/live` and a basic startup log. Build, run, inspect and test the image. Publish a versioned public image. Deploy that exact image to Azure and verify the endpoint and logs. Preserve a baseline release tag and evidence even after adding enhancements.

Example local commands (adapt names to the repository):

```bash
docker build -t eventflow:v0.1 .
docker run --rm -p 8080:8080 --env-file .env eventflow:v0.1
curl -fsS http://localhost:8080/health/live
docker login
docker tag eventflow:v0.1 DOCKER_USER/eventflow:v0.1
docker push DOCKER_USER/eventflow:v0.1
```

For Apple Silicon or other ARM development machines, publish an Azure-compatible `linux/amd64` image using `docker buildx build --platform linux/amd64 ... --push`, or a tested multi-platform manifest. Confirm the target architecture and registry manifest before deployment.

### 2.2 Mandatory evidence

| Requirement | Proof to capture |
|---|---|
| Dockerfile | Source file and explanation of build stages |
| Local build | Successful build terminal output and image listing |
| Local execution | Running container and working localhost URL/API |
| Public registry | Public repository, image tag and digest |
| Consumption environment | Azure resource overview/workload configuration |
| 0.25 vCPU / 0.5 GiB | Actual revision resource settings |
| Minimum replicas 0 | Actual scale settings |
| Public URL | Successful HTTPS page and API response |
| Logs | Actual container console/system logs containing a test request or startup event |

## 3. Product concept and business story

**EventFlow** is a cloud-based event discovery, ticket reservation and organizer management platform. Small and medium event organizers face irregular demand: very low traffic between events and sudden bursts when popular tickets become available. Fixed-capacity infrastructure can be expensive when idle and insufficient during peak demand. Manual ticket inventory and fragmented booking records can also cause overselling and operational confusion.

EventFlow addresses this with a responsive customer experience, an organizer console, transaction-safe inventory, elastic container hosting, persistent storage, automated deployments, safe releases and operational visibility.

Demo scenario: an organizer publishes a concert; customers reserve tickets; bookings appear in the organizer dashboard; a controlled synthetic traffic surge increases replica count; a release is introduced gradually and rolled back; persistent booking records remain intact. Demonstrate measured outcomes rather than claiming unverified savings or capacity.

**Users:** attendees, event organizers, administrators. **Non-goals:** real payment processing, real ticket resale, production-grade fraud detection, native mobile apps, Kubernetes clusters, unnecessary microservices. Use simulated checkout with clear labeling and no real card information.

## 4. Architecture and technical stack

Default stack (adapt if an existing repository has equivalent working technology): React + TypeScript + Vite, Tailwind CSS, accessible components, lightweight charting library; Python FastAPI with Pydantic and SQLAlchemy/Alembic; PostgreSQL as the preferred relational database; pytest and frontend tests; Docker multi-stage builds; Docker Hub public registry; GitHub Actions; Azure Container Apps Consumption; Azure Monitor/Log Analytics; Bicep and Azure CLI; k6 for load tests; Trivy for image scanning.

Choose an affordable available external database after checking subscription eligibility and costs. Azure SQL or Cosmos DB can be substituted only with an explicitly documented data consistency design. PostgreSQL is the default because transactional inventory updates are straightforward. Local development uses PostgreSQL via Docker Compose; an optional SQLite baseline mode is acceptable for a single local instance only, never for scaled production booking data.

```mermaid
flowchart TD
  U[Attendees and organizers] --> I[Azure HTTPS ingress]
  I --> R1[Stable revision: frontend + API replicas]
  I --> R2[Canary revision: frontend + API replicas]
  R1 --> DB[(Persistent cloud database)]
  R2 --> DB
  R1 --> M[Azure Monitor / Log Analytics]
  R2 --> M
  M --> A[Email alert action group]
  G[GitHub repository] --> CI[GitHub Actions: test, build, scan]
  CI --> H[Public Docker Hub images]
  CI --> D[Authorized Azure deployment]
  H --> R1
  H --> R2
  D --> I
```

Both revisions run the same stateless service architecture. React assets are compiled at build time and served by FastAPI (or an equivalent single-container arrangement). Use a single Uvicorn worker initially to respect the memory limit. Cache static assets appropriately; lazy-load heavy UI features. Store persistent records externally, not inside replica filesystems. Keep database connection pools small and bounded. Do not run schema migrations simultaneously on every replica: use a controlled migration step with backwards-compatible changes before traffic shifting.

## 5. Repository structure

```text
eventflow/
  frontend/               # React UI, routes, components, tests
  backend/                # FastAPI app, models, services, migrations, tests
  infra/                  # Bicep, parameters, deployment scripts
  scripts/                # local setup, seed, verification, demo utilities
  load-tests/             # k6 scenarios and test instructions
  .github/workflows/      # CI and authorized deployment
  docs/                   # architecture, report, evidence, runbooks
  Dockerfile
  .dockerignore
  docker-compose.yml
  .env.example
  README.md
```

## 6. Functional scope

### 6.1 Customer experience

| Feature | Implementation and acceptance |
|---|---|
| Event discovery | Search by title, category, date, venue; filter upcoming events; show real API-backed results, loading and empty states. |
| Event details | Hero artwork, venue/date/time, description, available ticket tiers, prices, remaining availability and clear reserve action. |
| Reservation | Choose quantity and tier, show price breakdown, validate limits, reserve through backend transaction; reject sold-out inventory. |
| Checkout | Clearly simulated payment; no card collection; success and failure flows; prevent duplicate submissions using idempotency keys. |
| Confirmation | Unique booking reference, downloadable/printable ticket and QR code containing an opaque validation token, not personal details. |
| Booking history | Authenticated attendee sees only their own bookings; status and cancellation where permitted. |
| Responsive UI | Full booking journey usable on desktop, tablet and mobile. |

### 6.2 Organizer and administration

| Feature | Implementation and acceptance |
|---|---|
| Dashboard | Real database-backed totals, bookings trend, revenue (simulated), sell-through, upcoming events and recent activity. |
| Event management | Create/edit/publish/unpublish events with validation; prevent invalid dates and prices; ownership restrictions. |
| Ticket inventory | Define ticket tiers, capacities and prices; prevent capacity reduction below existing confirmed reservations. |
| Booking management | Search/filter bookings; view details, cancel/refund simulated transactions according to rules; inventory restored exactly once. |
| Ticket validation | Organizer scans or enters QR token; validate event ownership, status and prior check-in; atomic single-use check-in. |
| Reports | Filtered CSV export with safe cell escaping (prevent formula injection); summaries reconcile with stored records. |
| Activity history | Record meaningful business actions with timestamps and actor identifiers; do not expose sensitive data. |
| Roles | Attendee, organizer, admin; enforce authorization server-side on every protected endpoint. |

### 6.3 Data integrity and API

Design tables for users, events, ticket tiers, bookings, booking items, check-ins and audit/activity records. Include primary/foreign keys, unique booking references and idempotency constraints, monetary amounts in integer minor units, UTC timestamps and explicit status enums. Add suitable indexes. Use database transactions and atomic conditional inventory updates or row locks. Verify with concurrent tests that capacity is never exceeded. Cancellation and check-in must be idempotent. Keep simulated payment state explicit. Use migrations and realistic deterministic seed data (e.g. 12 events across categories, varying ticket capacities and sample bookings).

Suggested API contract (document actual OpenAPI schema):

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/events` | Search and filter published events |
| GET | `/api/events/{id}` | Event details and current availability |
| POST | `/api/bookings` | Transaction-safe booking |
| GET | `/api/me/bookings` | Own bookings |
| POST | `/api/bookings/{id}/cancel` | Authorized cancellation |
| POST | `/api/organizer/events` | Create event |
| PATCH | `/api/organizer/events/{id}` | Update event |
| GET | `/api/organizer/dashboard` | Analytics |
| GET | `/api/organizer/bookings` | Booking management |
| GET | `/api/organizer/reports.csv` | Export |
| POST | `/api/organizer/check-in` | Validate and redeem ticket |
| GET | `/health/live` | Process liveness |
| GET | `/health/ready` | Readiness including essential dependencies |
| GET | `/api/system/info` | Safe version and replica metadata |
| GET | `/api/admin/operations` | Authorized operational metrics |

Use pagination, typed request/response schemas, consistent error responses, appropriate HTTP status codes, server-side validation and documented permissions. Use secure password hashing and short-lived authenticated sessions or tokens; do not expose seeded admin credentials in public docs or images. If cookie authentication is used, implement CSRF protection and secure cookie settings. Enforce ownership on object-level access.

## 7. UI/UX specification

Build a polished commercial-quality product, not a generic admin template. Establish a small design system: restrained neutral palette, one strong accent (e.g. indigo), accessible contrast, consistent typography, spacing, radius, icons and component states. Use properly licensed or original event imagery, consistent card crops and sensible fallbacks. Avoid excessive gradients, decoration, animation and unnecessary dashboard clutter.

Required screens: landing/event discovery, search/filter view, event details, reservation/checkout, confirmation/ticket, login, booking history, organizer overview, event editor, inventory management, booking list/details, check-in, reports/activity, cloud operations dashboard, 404 and error states. Desktop navigation should be intuitive; mobile navigation compact. All interactive controls must work. Use skeletons, inline validation, success notifications, retry states, keyboard navigation, visible focus, semantic labels, reduced-motion support and responsive layouts. Charts need readable labels, useful time ranges and accessible summaries. Avoid hardcoded dashboard numbers. Test at approximately 390px, 768px and 1440px widths.

## 8. Azure deployment specification

### 8.1 Resource configuration

| Setting | Required / chosen value |
|---|---|
| Resource group | `rg-eventflow` (dedicated) |
| Container Apps environment | `cae-eventflow` |
| Container App | `ca-eventflow` (adjust for uniqueness) |
| Region | User-approved supported region with quota |
| Workload profile | Consumption |
| Registry | Public Docker Hub or GHCR |
| CPU / memory | 0.25 vCPU / 0.5 GiB per replica |
| Min / max replicas | 0 / 5 for enhanced demo (baseline max may be 3) |
| Ingress | External, HTTPS, target port 8080, insecure HTTP disabled |
| Revision mode | Single for baseline; multiple for canary exercise |
| Tags | project=eventflow, environment=demo |
| Secrets | Azure Container Apps secrets or approved Key Vault references |

Check the installed Azure CLI and Container Apps extension, resource provider registration, subscription permissions, regional availability, quotas and budget before executing. The following is an illustrative CLI sequence; validate flags against the installed CLI and current official documentation before running. Do not substitute paid workload profiles silently.

```bash
az login
az account show
az extension add --name containerapp --upgrade
az group create --name rg-eventflow --location "$AZURE_REGION"
az containerapp env create --name cae-eventflow --resource-group rg-eventflow --location "$AZURE_REGION"
az containerapp create --name ca-eventflow --resource-group rg-eventflow \
  --environment cae-eventflow --image "$PUBLIC_IMAGE" --ingress external \
  --target-port 8080 --cpu 0.25 --memory 0.5Gi --min-replicas 0 --max-replicas 3
az containerapp show --name ca-eventflow --resource-group rg-eventflow
az containerapp logs show --name ca-eventflow --resource-group rg-eventflow --type console --tail 50
```

Configure external database connectivity, TLS, secure credentials and restricted network access using the selected service's supported mechanism. Do not claim a publicly exposed database is private. If network restrictions conflict with budget or dynamic outbound IPs, document the actual security boundary and obtain approval before using an alternative. Verify the actual revision settings, HTTPS endpoint, console logs and health probes. Record resource IDs without exposing secrets.

### 8.2 Docker production quality

Use multi-stage build (Node stage compiles frontend, Python runtime stage installs pinned dependencies and copies artifacts). Use a non-root runtime user, small base image, `.dockerignore`, reproducible dependency locks, no development server, no embedded credentials and a clear startup command. Ensure the runtime can write only necessary temporary files. Measure image size and container memory usage, and verify the app under the actual resource limit. Use version tags plus immutable digests/commit SHA rather than relying on `latest`. Scan with Trivy and document findings, fixes and any accepted exceptions.

## 9. Advanced cloud features (all requested enhancements)

### 9.1 Autoscaling and load testing — high priority

Configure HTTP concurrency-based scaling, initially target 10 concurrent requests per replica, minimum 0, maximum 5. Use k6 against only the authorized EventFlow URL, with bounded load and explicit stop conditions. Start with a smoke test, then ramp traffic gradually, sustain it long enough for Azure to observe demand, and cool down. Use a read-only event endpoint for general load and a separate controlled synthetic booking test against demo data. Do not stress unrelated services or exceed the agreed budget. Capture time series of replica count, throughput, p50/p95 latency, error rate, CPU/memory and cold-start behavior. Compare max-one-replica and scaled scenarios if safe and affordable, with consistent workload and settings. Actual scale transitions depend on sampling, cooldown and provisioning; never promise instantaneous scaling. Record the observed return to zero after inactivity. A continuously polling dashboard or external uptime check may prevent scale-to-zero: disable such polling during the idle experiment.

Acceptance: real Azure evidence of scale-out and subsequent scale-in (ideally zero), reproducible k6 script and results, documented limitations and no invented numbers.

### 9.2 CI/CD — high priority

GitHub Actions: on PR run lint, type checks, frontend/backend tests and Docker build; on approved main/release run tests, build a versioned image, scan it, publish to the public registry, and deploy to Azure using a least-privilege identity. Prefer GitHub OIDC federation for Azure rather than persistent service principal secrets. Use GitHub environment approvals for cloud deployments and scoped registry tokens for pushes. Use deployment concurrency controls and a smoke test after deployment. Block promotion on failing tests or unacceptable scan results; retain the previous known-good image. Ensure forks cannot access secrets. Provide workflow run links and evidence of a harmless visible code change deploying successfully.

### 9.3 Revisions, traffic splitting and rollback — high priority

Enable multiple revision mode. Publish stable v1 and visibly identifiable v2 with compatible database schema. Start v2 at zero or a small percentage of traffic; verify via revision-specific endpoint/label where supported. Split e.g. 80/20, then 50/50 for the demo. Use repeated independent requests and return safe version/replica metadata to demonstrate observed distribution (not necessarily exact for small samples). Verify both revisions work with the same database. Promote to 100% v2, then demonstrate rollback by restoring 100% v1 without rebuilding. Retain old revision until rollback test completes, then deactivate unused revisions to limit cost. Never deliberately break the shared production database.

### 9.4 Persistent cloud database — high priority

Provision user-approved database service, configure secure connection and migrations, seed demo records, and test persistence after container restart, revision replacement and scale-to-zero. Confirm cross-replica consistency and transactional inventory. Implement an appropriate backup/export and documented restore procedure if supported within budget. Avoid claiming backup is tested until a restore actually succeeds.

### 9.5 Monitoring, operational dashboard and alerts — high priority

Configure Azure Monitor metrics and, if approved, Log Analytics for container console/system logs. Emit structured JSON logs with timestamp, level, request ID, route, status, duration and safe revision metadata. Never log secrets, passwords, QR tokens or personal booking details. Use actual Azure metrics (verify available metric names and dimensions) for replica count, CPU, memory, requests, response time and HTTP errors. Use KQL queries for request errors, latency and revision activity where collected. Create an email action group and at least one error-rate or failure alert with a suitable evaluation window; trigger a bounded controlled failure on an isolated test revision and capture receipt if feasible.

Build an admin-only cloud operations screen: deployment version, replica identity, per-replica uptime, health, request activity, latency and available Azure metrics. Fetch cloud metrics through a backend using managed identity and minimal monitoring permissions; never put Azure credentials in the browser. If Azure metrics integration is blocked, show real app-level metrics and explicit links/instructions to Azure Portal, label unavailable values and distinguish instance-local from aggregate metrics. Do not display fabricated live charts. Use bounded caching and pause polling when idle scaling is being demonstrated.

### 9.6 Health checks and self-healing — high priority

Configure startup, readiness and liveness probes. Liveness checks process health without depending on remote database availability; readiness checks essential dependency availability with a short timeout; startup allows initialization. Tune periods and failure thresholds to observed startup times. Demonstrate recovery using an isolated test revision or controlled container failure, not a publicly accessible crash endpoint. Capture probe status, replica replacement or restart evidence, and post-recovery request success. Remove/disable any demo-only failure mechanism afterward.

### 9.7 Security and image scanning

Non-root runtime, minimal dependencies, pinned lockfiles, image vulnerability scan, HTTPS, secret management, least-privilege Azure and GitHub identities, input validation, role authorization, ownership tests, safe logging, basic authentication rate limiting, reasonable security headers and restricted administrative controls. Where feasible use managed identity for Azure monitoring and Key Vault. Scan dependencies and secrets in CI. Document threat model covering inventory races, unauthorized access, token theft, secret leakage, unsafe CSV and public image exposure. Fix critical issues before release; record any residual risk. Do not market this student project as production-certified.

### 9.8 Cost optimization and governance

Keep required small replica resources and scale to zero; bound replica count, load duration and log retention. Estimate costs using official Azure pricing for selected region and actual measured utilization. Include compute, requests, database, logs, networking and other ancillary charges. Free allowances are subscription-wide and may be subject to change; verify current pricing before quoting them. Compare a clearly defined always-on scenario against the measured consumption scenario; label estimates and assumptions. Create a budget and notification thresholds if permissions and budget allow; remember budgets notify rather than impose a hard spending cap. Use tags and Cost Analysis. Document cleanup and how to stop tests immediately.

### 9.9 Infrastructure as Code

Create Bicep modules or a compact template for environment, container app, scaling, ingress, tags, health probes, diagnostics and optional database/monitoring resources. Parameterize region, image reference, resource names and feature flags. Keep secrets out of checked-in parameter files and outputs. Provide deployment scripts and `what-if`/validation instructions. Prove reproducibility in a separate approved resource group only if budget permits; otherwise run template validation and document untested cloud execution. Do not delete shared resources. Preserve necessary evidence before cleanup.

## 10. Testing, evaluation and definition of done

| Area | Required tests |
|---|---|
| Unit | Price calculations, validation, inventory rules, authorization helpers |
| Integration | Database migrations, booking creation/cancellation, idempotency, check-in, ownership |
| Concurrency | Parallel requests for the last tickets; no overselling or duplicate booking/check-in |
| UI | Search, filters, checkout, ticket display, admin CRUD, reports, errors, mobile layout |
| Container | Clean build, local run, health endpoints, resource use, no embedded secrets |
| Cloud | Public HTTPS, required revision config, logs, database persistence, actual monitoring |
| Reliability | Health probes, safe rollback, smoke tests after deployment |
| Performance | Reproducible k6 scripts, measured latency/throughput/errors and scaling evidence |
| Security | Role boundaries, injection/invalid input handling, secret scan, image scan |
| Accessibility | Keyboard navigation, focus, contrast, labels, responsive behavior |

Run tests locally and in CI. Save actual command outputs, screenshots and test reports in `docs/evidence/` (sanitize them). For each requirement, mark PASS, FAIL, BLOCKED or NOT RUN, with evidence path and date. A feature is not done if it only has UI, mock data in place of intended real behavior, or undocumented errors. For cloud features requiring authorization, distinguish implementation-ready from deployed-and-verified.

## 11. Implementation sequence and checkpoints

| Phase | Work | Exit gate |
|---|---|---|
| 0 | Inspect repository, tools, subscription, budget and architecture decisions | Progress file and feasible plan |
| 1 | Minimal app, Dockerfile, local image, registry and authorized Azure deployment | All Task 14 mandatory checks pass or cloud blocker explicitly recorded |
| 2 | Data schema, migrations, seed data, auth, booking and inventory services | Transaction and authorization tests pass |
| 3 | Customer and organizer UI, QR tickets, exports, activity and responsive polish | Complete end-to-end product journey |
| 4 | External DB, probes, real logs, secure cloud configuration | Data persists; app fits mandatory resource limits |
| 5 | CI/CD, versioning, multi-revision releases, rollback | Verified workflow and release evidence |
| 6 | Scaling, load test, metrics, alerts, self-healing | Measured results and recovery evidence |
| 7 | Security scanning, Bicep, budget/cost analysis | Reproducible configuration and security report |
| 8 | Full QA, bug fixes, documentation, presentation and rehearsal | Final acceptance matrix and demo package |

Suggested schedule: 8 development days, not a guarantee: day 1 baseline; days 2–3 backend and UI; day 4 integration/deployment; days 5–6 cloud enhancements; day 7 tests, security and cost; day 8 documentation and rehearsal. Adjust to actual deadline. If time is constrained, prioritize mandatory deployment, complete booking journey, polished UI, real autoscaling, safe revisions, CI/CD, health checks and presentation evidence before optional refinements. Do not drop requested enhancements silently; record deferred items and reasons.

## 12. Presentation and storytelling

Prepare a professional 12-slide deck outline and speaker notes in `docs/PRESENTATION.md`. If slide creation tools are available and requested, create the actual deck; otherwise provide complete slide content and visual instructions. Use actual screenshots and measured results only.

| Slide | Story |
|---|---|
| 1 | EventFlow: scalable event booking and organizer operations |
| 2 | Business problem: bursts, idle capacity, overselling and fragmented operations |
| 3 | Fixed-capacity approach versus elastic cloud containers |
| 4 | Solution and user journey |
| 5 | Product walkthrough and organizer dashboard |
| 6 | Architecture: image, registry, ingress, replicas, database, monitoring |
| 7 | Task 14 evidence: Dockerfile, build, local run, registry, Azure settings and logs |
| 8 | Autoscaling and actual load-test results |
| 9 | CI/CD, revisions, traffic splitting, rollback and recovery |
| 10 | Security, monitoring, alerts and persistence |
| 11 | Cost comparison, business benefits, limitations |
| 12 | Conclusion and future work |

Opening narrative: Imagine a concert organizer releasing a limited number of tickets. Demand spikes within minutes, then falls away. A fixed-capacity system may struggle at peak demand while costing money during quiet periods. EventFlow addresses this with transaction-safe booking and a containerized cloud deployment that can adjust capacity and release updates safely. Our demonstration shows what we built and what we actually measured.

### Live demo runbook (approximately 10–14 minutes, adapt to instructor allowance)

1. Introduce the business problem and product in one minute.
2. Browse events, reserve a ticket using simulated checkout, show QR confirmation and booking history. Switch to organizer view and show the new booking and updated inventory.
3. Show Dockerfile, local container, public registry tag, Azure Consumption configuration (0.25 vCPU, 0.5 GiB, min 0), public URL and actual logs.
4. Start bounded k6 traffic; show real replica count, request rate and response time. Use recorded evidence if scaling takes longer than the demo slot.
5. Show two revisions and observed traffic distribution, promote v2 and roll back to v1. Verify existing bookings persist.
6. Show CI/CD workflow results, health probe/recovery evidence, security scan, real metrics and alert receipt if available.
7. Present measured costs/estimates, limitations and business impact. End with Task 14 checklist and additional achievements.

Prepare a backup screen recording or screenshots of slow asynchronous Azure operations, plus an offline local demo in case network access fails. Do not pass recorded evidence off as live. Keep test credentials private and reset demo data before rehearsal.

## 13. Required final deliverables

- Working source code and production-grade Dockerfile, `.dockerignore`, local Compose configuration and `.env.example`.
- Public versioned image repository and image digest, deployed Azure URL, actual resource configuration and logs (subject to authorized access).
- CI/CD workflow, Bicep templates, deployment and cleanup scripts, health probes and scaling configuration.
- Functional customer/organizer experiences and admin operations dashboard with clearly distinguished real vs simulated data.
- Database schema, migrations, seed script, automated tests, k6 scripts and measured results.
- `README.md`: overview, architecture, prerequisites, local run, configuration, testing, deployment and troubleshooting.
- `docs/ARCHITECTURE.md`, `docs/DEPLOYMENT.md`, `docs/SECURITY.md`, `docs/PERFORMANCE.md`, `docs/COST.md`, `docs/DEMO.md`, `docs/PRESENTATION.md`, `docs/PROJECT_REPORT.md`, `docs/ACCEPTANCE.md`, `docs/PROGRESS.md`, `docs/DECISIONS.md`, and sanitized `docs/evidence/`.
- Project report: objective, business problem, mandatory implementation, architecture, features, tests, results, costs, tradeoffs, limitations and future work. Include official documentation links checked during implementation.

## 14. Final agent handoff

At completion, report: (1) what was built, (2) every mandatory requirement and its proof, (3) each enhancement and verification status, (4) exact commands to run locally and deploy, (5) public URL and registry link if actually created, (6) actual test results and unresolved issues, (7) resources created and estimated/actual costs, (8) cleanup instructions, and (9) the presentation/demo package paths. Include any remaining manual steps, permissions or credentials needed from the user. Never claim a grade or successful deployment without evidence.

Start implementation now. Inspect the repository, record decisions, establish the mandatory baseline, and proceed through the phases. The final goal is a credible, polished business application that proves understanding of the entire container lifecycle: build, test, distribute, deploy, scale, observe, secure, release, recover and optimize.
