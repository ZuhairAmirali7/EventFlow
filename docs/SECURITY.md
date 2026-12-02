# EventFlow security

**This is a university project. It has not been penetration-tested, audited or certified, and must not be described as production-ready.**
Status as of 2026-11-29: controls below are implemented in code and, where stated, verified by local automated tests or a local container run. Cloud-side controls are implementation-ready and **NOT YET EXECUTED** unless stated.

## 1. Threat model

| # | Threat | Impact | Mitigation (implemented) | Verified |
|---|---|---|---|---|
| T1 | Inventory race: concurrent buyers oversell a tier; duplicate submits double-book; double check-in | Financial/operational integrity | Atomic conditional `UPDATE ... WHERE sold + q <= capacity`, `CHECK (sold <= capacity)`, idempotency key unique per user, single-use conditional check-in, cancel restores inventory once ([ARCHITECTURE.md](ARCHITECTURE.md) section 5) | Local concurrency tests (30 parallel bookings, capacity 5: 5 succeed, 25 `SOLD_OUT`; 10 parallel check-ins: 1 success; 10 parallel cancels: restored once; 10 identical idempotent requests: 1 booking). Cloud run NOT RUN |
| T2 | Unauthorized access / IDOR: reading or changing another user's booking, event or ticket; privilege escalation | Data exposure, fraud | Server-side role checks on every protected route; ownership enforced in the service layer; foreign objects return 404 (existence not leaked), foreign check-in 403; `ticket_token` returned only to the booking owner; organizers see masked attendee e-mail; admin endpoints need role `admin`; registration always creates `attendee` | Backend tests; local end-to-end run (foreign organizer check-in 403, attendee on admin ops 403) |
| T3 | Token theft / XSS | Account takeover for the token lifetime | CSP `default-src 'self'; script-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`, no inline scripts, React output escaping, 60-minute JWT expiry, token in `sessionStorage` (cleared when the tab closes) | Headers observed on the local container. No external XSS test performed |
| T4 | Secret leakage (repo, image, logs) | Credential compromise | `.env*` git-ignored and excluded by `.dockerignore`; image contains no credentials; secrets passed as Container Apps secrets (`secretRef`); app refuses to start with a default/short `JWT_SECRET` outside `local`; logs omit bodies, queries, tokens, passwords; gitleaks in CI | Config validation by tests; gitleaks run is CI-only (NOT RUN) |
| T5 | CSV formula injection in the export | Code execution in a spreadsheet opened by an organizer | Cells starting with `= + - @ TAB CR` are prefixed with `'` (`services/csv_export.py`) | Unit tests |
| T6 | Public image exposure: the Docker Hub repository is public | Anyone can pull and inspect it | The image holds no secrets or customer data; `.dockerignore` excludes `.env*`, tests and dev files; demo data is synthetic and loaded at runtime, not baked in | Local image run with no `.env` baked in. Docker Hub scan NOT RUN |
| T7 | Brute-force or credential stuffing on login | Account takeover | argon2id password hashing (time 2, memory 19 MiB, parallelism 1); dummy-hash verification for unknown users (no user enumeration by timing); 10 login attempts per minute per IP+e-mail, `429` with `Retry-After`; uniform "Invalid email or password" | Backend tests for the limiter. Limit is per replica (see residual risks) |
| T8 | Supply chain: vulnerable or malicious dependencies and base images | Remote compromise | Pinned Python versions in `requirements.txt`, committed `package-lock.json`, `npm ci`; slim base images; Trivy image scan in CI (fixable CRITICAL fails the build; HIGH/CRITICAL reported as SARIF); build provenance and SBOM attestations in the release workflow; actions pinned by tag | Trivy local scan NOT RUN (no registry access in the sandbox); CI scan NOT RUN |
| T9 | Injection (SQL, header, path traversal) | Data exposure | SQLAlchemy parameterised queries; `LIKE` wildcards in search are escaped; Pydantic validation; request IDs restricted to `[A-Za-z0-9-]{1,64}`; the SPA file handler resolves paths and rejects anything outside `STATIC_DIR` | Backend tests, local run |
| T10 | Over-privileged cloud identity | Lateral movement | Deployment identity via GitHub OIDC (no stored client secret), Contributor scoped to `rg-eventflow` only, federated subject restricted to the `production` environment; the app's managed identity gets Monitoring Reader on the app resource only | Bicep and scripts statically validated; identity NOT created |

## 2. Controls and code pointers

| Control | Where |
|---|---|
| Password hashing (argon2id), constant-ish time verify | `backend/app/security.py` |
| JWT HS256, `exp` and `sub` required, algorithm pinned | `backend/app/security.py`, `deps.py` |
| Role dependencies (`Organizer`, `Admin`) | `backend/app/deps.py` |
| Ownership and visibility rules | `backend/app/services/booking_service.py`, `backend/app/routers/organizer.py` (`owned_event`), `events.py` |
| Login rate limiter | `backend/app/security.py` (`SlidingWindowLimiter`), `routers/auth.py` |
| Security headers, request ID | `backend/app/middleware.py` |
| Error envelope without stack traces; exception logging with type and location only | `backend/app/errors.py`, `logging.py` |
| Input validation (quantities, dates, prices, `image_url` must be a same-origin path or https URL) | `backend/app/schemas.py` |
| CSV safe cells | `backend/app/services/csv_export.py` |
| Startup guard for `JWT_SECRET`, seeding disabled in production | `backend/app/config.py`, `main.py` |
| Non-root user uid/gid 10001, no home, no shell; code owned by root and read-only to the app | `Dockerfile` |
| Read-only root filesystem, `cap_drop: ALL`, `no-new-privileges`, CPU/memory limits | `docker-compose.yml`, CI smoke step |
| HTTPS only (`allowInsecure: false`), secrets as `secretRef`, DB `sslmode=require` | `infra/main.bicep`, `.env.example` |
| Image scan, secret scan, minimal workflow permissions, deploy skipped on forks, environment approval gate | `.github/workflows/ci.yml`, `release.yml` |
| Budget notification (does not cap spending) | `infra/budget.bicep` |

Security headers sent on every response: `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` (camera allowed for the same origin only, for the QR scanner) and `Strict-Transport-Security` when `APP_ENV` is not `local`. They were observed on the locally running container on 2026-11-29. The `/api/docs` page uses a looser CSP that allows the Swagger UI CDN.

Cookies are not used, so CSRF protection is not needed (D3).

## 3. Residual risks

| Risk | Detail | Possible improvement |
|---|---|---|
| Per-replica rate limiting | The limiter and request metrics are in memory. With up to 5 replicas the effective limit is up to 5 times higher, and counters reset on restart or scale-to-zero | Shared store (database table or Redis) or an API gateway |
| JWT in `sessionStorage` | Readable by any script that runs in the page. CSP and short expiry reduce, not remove, the risk. No server-side revocation before expiry | HttpOnly SameSite cookie plus CSRF protection, refresh tokens, revocation list |
| Public database endpoint | The planned Neon Postgres is reachable from the internet. Protection is TLS (`sslmode=require`) and a strong password, **not private networking**. Container Apps Consumption egress IPs are not fixed, so an IP allow-list is not practical here | Private endpoint / VNet integration (extra cost and complexity), least-privilege database role |
| No WAF or DDoS front door | The Container Apps ingress is exposed directly. Scale-out is capped at 5 replicas, which also bounds cost but means a flood can degrade the service | Azure Front Door with WAF, request throttling |
| `image_url` may be any https URL | Validation allows it, but the CSP `img-src 'self' data:` blocks external images in the browser | Keep the CSP; use only bundled art or add a controlled image host |
| Seed data and demo accounts | Demo accounts exist in the demo database; their password comes from `SEED_DEMO_PASSWORD` and is never published | Remove or rotate demo accounts after the demo |
| Secrets in Container Apps secrets | Stored by the platform, visible to anyone with access to the app resource | Key Vault references with managed identity |
| Third-party GitHub Actions pinned by tag | A moved tag could change behaviour | Pin by commit SHA (noted in `DEPLOYMENT.md`) |
| No security testing beyond unit/integration tests | No DAST, fuzzing or external review | Run ZAP or similar against a test deployment |

## 4. Scanning

| Scan | Tool | Where | Status |
|---|---|---|---|
| Image vulnerabilities (HIGH/CRITICAL SARIF, plus a gate on fixable CRITICAL) | Trivy | CI job `docker`, and on the pushed digest in `release.yml` | Configured. **NOT RUN**: the sandbox has no Trivy and no registry access. Findings, fixes and accepted exceptions: `<TO FILL: CI Trivy summary and run link>` |
| Secrets in git history | gitleaks | CI job `secret-scan` | Configured, **NOT RUN** |
| Lint and static checks | ruff (backend), ESLint and `tsc` (frontend) | CI | Run locally 2026-11-29: clean |
| Dependency audit (`pip-audit`, `npm audit`) | not configured | n/a | Not done |

## 5. Operational security checklist (for the demo)

- Set `JWT_SECRET` and `SEED_DEMO_PASSWORD` from a password manager; never put them in the repository, the image, screenshots or slides.
- Sanitise evidence before committing (`scripts/evidence-capture.sh` removes secret values and masks connection strings; still review the files).
- Keep the Docker Hub repository free of secrets; treat it as public source.
- After the project: delete the resource group, revoke the Docker Hub token, remove the federated credential, rotate the database password or delete the Neon project.
