# EventFlow live demo runbook (10 to 14 minutes)

Status as of 2026-11-29: the local parts (steps 1, 2, 3a, 3b) can be run now with Docker Compose. The Azure parts (3c to 3e, 4, 5, 6) are **implementation-ready and NOT YET EXECUTED**; they need the deployed URL and evidence that does not exist yet. Where a step says `<TO CAPTURE>`, record the real artefact during the rehearsal and keep it as backup. Never present recorded evidence as live.

## 0. Before the demo (30 minutes earlier)

| Task | Command / action |
|---|---|
| Fresh demo data | `docker compose --profile seed run --rm seed` locally; for Azure, re-run the seed job (see [DEPLOYMENT.md](DEPLOYMENT.md) section 8) |
| Credentials ready, not on screen | Seed password from your password manager (`SEED_DEMO_PASSWORD`); do not show `.env` |
| Note the URL | `https://<fqdn>` from `az containerapp show -n ca-eventflow -g rg-eventflow --query properties.configuration.ingress.fqdn -o tsv` |
| Warm-up decision | Decide whether to show a cold start. If yes, make sure zero replicas first: `az containerapp replica list -n ca-eventflow -g rg-eventflow -o table` (empty) |
| Tabs open | App (attendee), app in a second browser profile (organizer), Azure portal on the container app, GitHub Actions run, Docker Hub repo, terminal with `BASE_URL` exported |
| Stop pollers | Close the admin operations tab before the idle/scale-to-zero part; it polls every 10 s |
| Backup assets | `docs/evidence/ui/*.png` (exists), `<TO CAPTURE: screen recording of scale-out>`, `<TO CAPTURE: portal screenshots>`, local stack running (`scripts/local-up.sh`) |

## 1. Problem and product (about 1 minute)

Say: ticket sales come in bursts; fixed capacity is idle or overloaded; overselling and scattered records hurt organizers. Show the home page (`/`). Fallback image: `docs/evidence/ui/home-desktop.png`.

## 2. Customer and organizer journey (about 3 minutes)

| Step | Click / command | Point out |
|---|---|---|
| a | Home: type a word in search, pick a category chip | API-backed results, remaining tickets on cards |
| b | Open an event (for example "Neon Nights Festival"), choose quantity 2 of "General Admission" | Price breakdown with 5% simulated fee, limits |
| c | Sign in as `attendee@eventflow.demo` (the page asks you to sign in before booking), proceed to checkout | Labelled **simulated** payment, no card fields |
| d | Confirm; open the ticket | Booking reference `EF-XXXXXX`, QR contains only an opaque token, "Print ticket" |
| e | Reload or double-click Confirm | Idempotency: same reference returned, not a second booking |
| f | "My bookings" | Own bookings only |
| g | Second browser profile, sign in as `organizer@eventflow.demo`: "Organizer" overview | Dashboard totals and trend from the database, remaining inventory dropped by 2 |
| h | Bookings, search the reference; Check-in, paste the token (or scan the QR) | Single-use check-in; scan again to show `ALREADY_CHECKED_IN` |
| i | "Export CSV" on bookings | Safe cells, simulated payment status column |

Screens for fallback: `docs/evidence/ui/event-desktop.png`, `organizer-desktop.png`, `organizer-bookings-desktop.png`, `organizer-check-in-desktop.png`, and tablet/mobile variants.

## 3. Container and cloud evidence (about 3 minutes)

a. **Dockerfile** (editor): three stages: Node builds the SPA, a Python stage installs pinned dependencies into a venv, the slim runtime copies both, runs as uid 10001, `HEALTHCHECK` on `/health/live`, one Uvicorn worker on 8080.

b. **Local run** (terminal):

```bash
docker image ls eventflow
docker compose ps
curl -fsS http://localhost:8080/health/live
curl -fsS http://localhost:8080/api/system/info
docker stats --no-stream
```

Backup: `docs/evidence/local/docker-build.log` (note: built with stand-in base images in the sandbox; say so).

c. **Registry** (browser): Docker Hub public repository with the version tag; terminal `docker buildx imagetools inspect <user>/eventflow:<tag>` for the digest. `<TO CAPTURE>`

d. **Azure settings** (portal or CLI), each from the real app:

```bash
az containerapp show -n ca-eventflow -g rg-eventflow --query "properties.template.containers[0].resources"   # 0.25 / 0.5Gi
az containerapp show -n ca-eventflow -g rg-eventflow --query "properties.template.scale"                      # min 0, max 5, http rule
az containerapp env show -n cae-eventflow -g rg-eventflow --query "properties.workloadProfiles"               # Consumption
```

e. **Public URL and logs**:

```bash
curl -s https://<fqdn>/api/system/info
az containerapp logs show -n ca-eventflow -g rg-eventflow --type console --tail 20
```

Point at a JSON request line with `request_id`, `route`, `status`, `duration_ms`, `revision`, `replica`.

## 4. Autoscaling (about 2 minutes live, rest as recorded evidence)

```bash
export BASE_URL=https://<fqdn>
k6 run -e BASE_URL=$BASE_URL -e PEAK_VUS=40 -e DURATION_SCALE=0.5 load-tests/scale-read.js
# in a second terminal:
while true; do date -u +%T; az containerapp replica list -n ca-eventflow -g rg-eventflow --query "length(@)" -o tsv; sleep 15; done
```

Show the portal "Replica Count" and "Requests" charts and the admin **Cloud operations** screen (nav item "Operations", `/admin/operations`, sign in as admin; the replica table fills as requests spread). Scaling can take longer than the slot: switch to the recorded run `<TO CAPTURE: replica chart, k6 summary>` and say it is recorded. Do not claim instant scaling and do not quote numbers that are not in [PERFORMANCE.md](PERFORMANCE.md).

## 5. Revisions, rollback and persistence (about 2 minutes)

```bash
scripts/canary.sh status
scripts/canary.sh split <stable-revision> <v2-revision> 20
scripts/canary.sh observe $BASE_URL 100        # tally of revisions from /api/system/info
scripts/canary.sh promote <v2-revision>
scripts/canary.sh rollback <stable-revision>   # no rebuild
```

Re-open "My bookings" to show earlier bookings survived (same database). Say that small samples give approximate ratios. Backup: `<TO CAPTURE: observe output>`.

## 6. CI/CD, health, security, cost (about 2 minutes)

- GitHub Actions: the latest `CI` and `Release and deploy` runs (jobs, Trivy step, approval gate, smoke test). `<TO CAPTURE: run links>`
- Health/recovery: only if an isolated test revision was actually used; show probe events from `ContainerAppSystemLogs_CL` (KQL in [DEPLOYMENT.md](DEPLOYMENT.md) section 9). `<TO CAPTURE>`
- Security: [SECURITY.md](SECURITY.md) residual risks (public DB endpoint, per-replica rate limit).
- Cost: [COST.md](COST.md): free grant (200 replica-hours at 0.25 vCPU / 0.5 GiB), the budget, and the measured cost record when filled.

## 7. Close (about 1 minute)

Task 14 checklist from [ACCEPTANCE.md](ACCEPTANCE.md): Dockerfile, local build and run, public registry, Consumption environment, 0.25 vCPU / 0.5 GiB, min replicas 0, public URL, logs. Report only items with PASS and evidence; state the items that are still pending.

## Backup plans

| Failure | Plan |
|---|---|
| No network or Azure slow | Run the local stack (`scripts/local-up.sh`, <http://localhost:8080>) for sections 1 to 3b; show recorded cloud evidence labelled as recorded |
| Cold start takes long | Say it is the min-replicas-0 trade-off; show `curl -w '%{time_total}'` result or the recorded cold-start measurement |
| Scaling too slow for the slot | Use the recorded run and the portal charts of the earlier run |
| Login fails or 429 | Rate limit is 10 attempts per minute per IP and e-mail: wait for `Retry-After` |
| Database (Neon) slow after idle | Hit `/health/ready` once before starting; mention the free-tier idle suspend |
| Everything fails | Slides with screenshots (`docs/evidence/ui/`) and [PRESENTATION.md](PRESENTATION.md) speaker notes |

## After the demo

Stop k6, deactivate extra revisions, then follow the cleanup procedure in [COST.md](COST.md) section 6.
