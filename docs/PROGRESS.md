# Progress

_Last updated: 2026-11-29 (Asia/Karachi)_

## Environment findings (Phase 0)
- Sandbox: Docker 29.9, Node 22, Python 3.13, PostgreSQL 16, git. Installed during the work: shellcheck, actionlint, yamllint, Bicep 0.49.2, k6 0.54.0 and Playwright Chromium. **Trivy and `az` are not available.**
- **Every public container registry (Docker Hub, GHCR, MCR, ECR Public, Quay) is blocked from the sandbox.** The Dockerfile was validated here against locally assembled stand-in base images (D8). The real build and push run on the student's machine (D11).
- Azure is driven through the student's own Azure Portal session (Claude in Chrome), one approved step at a time.

## Phase status
| Phase | Status | Evidence / notes |
|---|---|---|
| 0 Inspect & decide | DONE | `docs/API_CONTRACT.md`, `docs/DECISIONS.md` (D1–D11) |
| 1 Baseline container | LOCAL DONE, CLOUD PENDING | Local build and run with the stand-in base: `docs/evidence/local/`. Pending: official-base build, push to `docker.io/zuhairamirali7/eventflow`, Azure deploy |
| 2 Backend | DONE | 68 pytest tests incl. concurrency (`docs/evidence/local/backend-tests.txt`). Contract refinements are listed at the end of `docs/API_CONTRACT.md` |
| 3 UI | DONE | 51 vitest tests; screenshots `docs/evidence/ui/` at 1440/768/390 |
| 4 External DB / probes | IN PROGRESS | Neon project `eventflow` (Singapore) created. Probes in `infra/main.bicep`. Pending: migrate + seed against Neon, deploy |
| 5 CI/CD & revisions | IMPLEMENTATION-READY | `.github/workflows/`, `scripts/canary.sh`. Needs a GitHub repo + secrets |
| 6 Scaling/metrics/alerts | IMPLEMENTATION-READY | `load-tests/`, Bicep alert. Needs a deployed app |
| 7 Security / Bicep / cost | PARTIAL | Bicep validated statically; budget `budget-eventflow` ($10, alerts 50/80/100%) created; Trivy NOT RUN |
| 8 QA & docs | DRAFTED | All docs written; cloud results are `<TO FILL>` |

## Azure resources created (subscription "Azure for Students")
| Resource | Where | Created | Cost |
|---|---|---|---|
| Resource group `rg-eventflow` | Southeast Asia, tags project=eventflow, environment=demo | 2026-11-29 via Portal | free |
| Budget `budget-eventflow` | scope rg-eventflow, $10/month, actual-cost alerts 50/80/100% to the student's IBA email | 2026-11-29 via Portal | free |

External: Neon project `eventflow` (free plan, AWS ap-southeast-1), created 2026-11-29 via the Neon console.

## Next steps
1. Student: unzip the repo, create `.env`, run `scripts/build-and-push.sh` (build → run → push) on Docker Desktop, make the Docker Hub repo public, and send back the image tag + digest.
2. Create the Container Apps environment + app (0.25 vCPU / 0.5 GiB / min 0 / max 3) through the Portal with the pushed image; the student pastes DATABASE_URL and JWT_SECRET into the secret fields.
3. Run migrations + seed against Neon from the student's machine, verify HTTPS, capture logs → Task 14 complete.
4. Enhancements: scale rule + k6, multiple-revision canary/rollback, Log Analytics + alert, GitHub Actions (if the student creates a GitHub repo).

## Needs from the student
- A Docker Desktop run (registry access) and a Docker Hub access token (kept on their machine).
- Pasting secrets into Azure (Claude does not type passwords or connection strings).
