# EventFlow presentation (12 slides)

Status as of 2026-11-29: this is an outline with speaker notes, not a finished deck. Use only real screenshots and measured numbers. Items marked `<TO CAPTURE>` or `<TO FILL>` do not exist yet; if they are still missing at presentation time, say so on the slide ("pending") rather than showing placeholders as results. Recorded evidence must be labelled "recorded".

Opening line: "Imagine a concert organizer releasing a limited number of tickets. Demand spikes within minutes, then falls away. A fixed-capacity system may struggle at the peak and cost money in the quiet periods. EventFlow addresses this with transaction-safe booking and a containerized deployment that can adjust capacity and release updates safely. We will show what we built and what we actually measured."

Visual style: restrained neutral palette with one indigo accent, as in the app; at most 5 bullets per slide; screenshots over diagrams of text.

---

## Slide 1. EventFlow: scalable event booking and organizer operations

- Task 14: Docker + Azure Container Apps
- Team / student name, course, date
- One line: ticket booking that cannot oversell, on containers that scale to zero

Visual: `docs/evidence/ui/home-desktop.png`.

Speaker notes: introduce yourself and the goal. Mention that payments are simulated and that data is demo data.

## Slide 2. The business problem

- Demand arrives in bursts (ticket releases), idle in between
- Paying for idle capacity, or failing at the peak
- Overselling when many buyers hit the last tickets
- Bookings, check-ins and reports scattered across tools

Visual: simple burst-then-idle sketch (draw it; do not present it as data).

Speaker notes: frame as a small organizer's problem. No claims about industry statistics unless you cite a source.

## Slide 3. Fixed capacity versus elastic containers

- Fixed: size for the peak, pay all month (model: 1 replica x 0.25 vCPU x 0.5 GiB x 730 h = 657,000 vCPU-s and 1,314,000 GiB-s)
- Elastic: 0 to 5 replicas, pay for active time, free monthly grant of about 200 replica-hours at this size
- Trade-off: cold start after idle, scaling is not instant

Visual: two-column table from [COST.md](COST.md) section 2.1. Add measured replica-hours only once `<TO FILL>` exists.

Speaker notes: say clearly this is a model from the official free grant and arithmetic; the measured comparison comes later. Rates are not quoted because they were not verified.

## Slide 4. Solution and user journey

- Attendee: discover, reserve, simulated checkout, QR ticket
- Organizer: publish events, track sales, check in tickets, export reports
- Admin: cloud operations view
- One container, one database, one deployable version

Visual: journey strip of `event-desktop.png`, `organizer-desktop.png`, `organizer-check-in-desktop.png`.

Speaker notes: walk the three roles in one sentence each.

## Slide 5. Product walkthrough and organizer dashboard

- Real database-backed totals, trend, sell-through, activity
- Booking list with masked attendee data, safe CSV export
- Responsive: desktop, tablet, mobile

Visual: `organizer-desktop.png`, `organizer-bookings-desktop.png`, `event-mobile.png` side by side. These screenshots were captured with headless Chromium on 2026-11-29 from seeded demo data; say "demo data, simulated revenue".

Speaker notes: this is the slot for a short live clip of the journey ([DEMO.md](DEMO.md) section 2).

## Slide 6. Architecture

- Browser to HTTPS ingress to a replica (FastAPI + compiled React, uid 10001)
- PostgreSQL over TLS (Neon free tier, Singapore; public endpoint, protected by TLS + password)
- Logs to Log Analytics; GitHub Actions to a public Docker Hub image deployed by digest

Visual: the mermaid diagram from [ARCHITECTURE.md](ARCHITECTURE.md) section 1, redrawn as a slide graphic.

Speaker notes: why one container (simple, fits 0.25 vCPU / 0.5 GiB, atomic releases). Why stateless replicas. Be explicit that the database is not private networking.

## Slide 7. Task 14 evidence

- Dockerfile: multi-stage, non-root, health check
- Local build and run: `docs/evidence/local/docker-build.log` (stand-in base images in the sandbox; official-base rebuild pending)
- Registry: public Docker Hub repo, tag and digest `<TO FILL: digest>`
- Azure: Consumption environment, 0.25 vCPU / 0.5 GiB, min replicas 0 `<TO CAPTURE: az containerapp show output>`
- Public URL and console logs `<TO CAPTURE>`

Visual: Dockerfile excerpt, terminal screenshots, portal "Containers" and "Scale" blades `<TO CAPTURE>`.

Speaker notes: go through the nine rows of the checklist in [ACCEPTANCE.md](ACCEPTANCE.md); mark each PASS or pending honestly. This slide is the core of the grade.

## Slide 8. Autoscaling and load-test results

- Scale rule: HTTP concurrency 10 per replica, min 0, max 5
- Measured: peak replicas `<TO FILL>`, p50/p95 `<TO FILL>`, error rate `<TO FILL>`, time to scale out `<TO FILL>`, time back to zero `<TO FILL>`
- Booking burst: `<TO FILL>` booked, `<TO FILL>` sold out, oversold: `<TO FILL>`
- Local baseline already known: 30 parallel bookings on a 5-ticket tier gave 5 successes and 25 `SOLD_OUT`

Visual: replica-count chart and k6 summary `<TO CAPTURE>`; clearly labelled recorded run if not live.

Speaker notes: explain how the test is bounded and why the first request is slower (cold start). Do not promise instant scaling. If the cloud run is not done, replace the measured bullets with "pending" and show only the local concurrency result.

## Slide 9. CI/CD, revisions, rollback and recovery

- CI: lint, 68 backend and 51 frontend tests, Docker build and smoke, Trivy, gitleaks
- Release: tag, build, push by digest, approval gate, OIDC login, smoke test, automatic rollback
- Canary: 20% then 50% traffic split, promote, rollback with no rebuild `<TO CAPTURE: observe output>`
- Recovery: probes (startup, liveness, readiness) `<TO CAPTURE if tested>`

Visual: workflow run screenshot `<TO CAPTURE>`; revision table from the portal `<TO CAPTURE>`.

Speaker notes: state which parts were executed. Workflows are statically validated (actionlint) only until a real run exists.

## Slide 10. Security, monitoring, alerts and persistence

- Threat model: oversell races, IDOR, token theft, CSV injection, public image, brute force
- Controls: atomic SQL, role + ownership checks, argon2id, rate limit, CSP, non-root read-only container
- Residual risks: per-replica rate limit, token in `sessionStorage`, public DB endpoint, no WAF
- Monitoring: structured JSON logs, KQL, metric alert (5xx) `<TO CAPTURE if triggered>`
- Persistence: bookings survive restart, revision change and scale to zero `<TO CAPTURE>`

Visual: [SECURITY.md](SECURITY.md) threat table; KQL result `<TO CAPTURE>`.

Speaker notes: say "not production-certified". Do not claim backups work (no restore has been tested).

## Slide 11. Cost, business benefits and limitations

- Budget $10 (Azure for Students, $84.04 of $100 at the start); budget alert 50/80/100% (notifies only)
- Measured cost: `<TO FILL from Cost Analysis>`
- Benefits: pay for use, safe releases, no overselling (tested locally)
- Limitations: cold start, free-tier database limits, simulated payments, instance-local rate limiting and metrics, nothing load-tested at real scale

Visual: Cost Analysis screenshot `<TO CAPTURE>`.

Speaker notes: mention the unrelated Task 9 VM disk and IP that also draw on the credit. Do not publish estimated savings as measured.

## Slide 12. Conclusion and future work

- Delivered: containerized full-stack product, IaC, CI/CD, tests, runbooks
- Verified locally; cloud verification status per [ACCEPTANCE.md](ACCEPTANCE.md)
- Future work: private database networking, Key Vault, shared rate limiting, cookie sessions, WAF, real payments sandbox, dependency auditing
- Thank you / questions

Visual: Task 14 checklist with PASS / pending marks.

Speaker notes: end on what was built and what was measured; invite questions; keep the backup slide ready (rate limiting, cold start, why Neon).

---

## Appendix slides (optional, for questions)

- Data model ER diagram ([ARCHITECTURE.md](ARCHITECTURE.md) section 4)
- Concurrency SQL ([ARCHITECTURE.md](ARCHITECTURE.md) section 5)
- Cost formula and free grant arithmetic ([COST.md](COST.md))
