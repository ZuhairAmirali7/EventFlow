# EventFlow deployment runbook (Docker Hub + Azure Container Apps)

**Status: implementation-ready, not yet executed.** Nothing in this document has been run against a real Azure
subscription or Docker Hub account. The Dockerfile, compose file, Bicep, scripts and workflows were validated
statically only (see "Validation performed" at the end). Replace every `<placeholder>` and record real outputs as evidence.

Official documentation (URLs written from memory; **not re-verified in this session** because the sandbox could not reach learn.microsoft.com, so confirm they still resolve and that CLI flags still match):

- Container Apps overview: https://learn.microsoft.com/azure/container-apps/overview
- Scaling rules: https://learn.microsoft.com/azure/container-apps/scale-app
- Revisions and traffic splitting: https://learn.microsoft.com/azure/container-apps/revisions , https://learn.microsoft.com/azure/container-apps/traffic-splitting
- Health probes: https://learn.microsoft.com/azure/container-apps/health-probes
- Jobs: https://learn.microsoft.com/azure/container-apps/jobs
- Secrets: https://learn.microsoft.com/azure/container-apps/manage-secrets
- Logs and monitoring: https://learn.microsoft.com/azure/container-apps/log-monitoring , https://learn.microsoft.com/azure/container-apps/metrics
- Billing: https://learn.microsoft.com/azure/container-apps/billing
- GitHub OIDC with Azure: https://learn.microsoft.com/azure/developer/github/connect-from-azure-openid-connect

## 1. Prerequisites

- Azure subscription with permission to create resource groups and Container Apps, and an approved budget and region (user decision, see PROGRESS.md blockers).
- Azure CLI >= 2.60 and the extension: `az extension add --name containerapp --upgrade`
- Docker with buildx, a Docker Hub account and an access token with Read and Write scope for the single repository.
- `jq`, `curl`, `python3`; `k6` for load tests.
- Resource providers (done by the scripts): `az provider register --namespace Microsoft.App --wait` and `Microsoft.OperationalInsights`.

## 2. Build locally

```bash
cp .env.example .env            # edit placeholders
scripts/local-up.sh             # compose: db, migrate, seed, app on http://localhost:8080
curl -fsS http://localhost:8080/health/live
docker image ls eventflow       # evidence: image size
docker stats --no-stream        # evidence: memory against the 512M limit
```

Plain build and run (matches MASTER_PLAN 2.1):

```bash
docker build -t eventflow:v0.1 --build-arg APP_VERSION=0.1.0 --build-arg GIT_SHA=$(git rev-parse --short HEAD) .
docker run --rm -p 8080:8080 --env-file .env eventflow:v0.1
```

`--env-file` does not strip inline comments; `.env.example` therefore keeps comments on their own lines.

Base images are the `NODE_IMAGE` / `PYTHON_IMAGE` build args (defaults `node:22.12-alpine`, `python:3.12-slim-bookworm`). For reproducible release builds pin them by digest:
`docker buildx imagetools inspect python:3.12-slim-bookworm` and pass `--build-arg PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:...`.

## 3. Push to Docker Hub

Azure Container Apps Consumption runs `linux/amd64`. On Apple Silicon or ARM you must build that platform explicitly:

```bash
docker login -u <dockerhub-user>
docker buildx build --platform linux/amd64 \
  --build-arg APP_VERSION=0.1.0 --build-arg GIT_SHA=$(git rev-parse --short HEAD) --build-arg BUILD_DATE=$(date -u +%FT%TZ) \
  -t <dockerhub-user>/eventflow:0.1.0 --push .
# record the immutable digest (evidence for "public registry")
docker buildx imagetools inspect <dockerhub-user>/eventflow:0.1.0
```

On Docker Hub create the repository as **Public** (Task 14: public registry; Azure then needs no registry credentials). Treat the image as public source material: it must contain no secrets (the `.dockerignore` excludes `.env*`). Deploy by digest: `docker.io/<user>/eventflow@sha256:<digest>`.

The release workflow does the same on a `vX.Y.Z` tag (section 12).

## 4. Task 14 mandatory baseline (plain Azure CLI)

```bash
export AZURE_REGION=<approved-region>
export PUBLIC_IMAGE=docker.io/<dockerhub-user>/eventflow@sha256:<digest>
# optional: DATABASE_URL, JWT_SECRET (stored as Container Apps secrets)
scripts/deploy-azure-cli-baseline.sh
```

It creates `rg-eventflow`, the Consumption environment `cae-eventflow`, and `ca-eventflow` with `--cpu 0.25 --memory 0.5Gi --min-replicas 0 --max-replicas 3`, external ingress on target port 8080. Then open `https://<fqdn>/health/live` and read the logs (section 9). With min replicas 0 the first request after idle includes a cold start.

## 5. Bicep deployment (reproducible, with probes, scale rule, monitoring, alert)

```bash
export AZURE_REGION=<region> PUBLIC_IMAGE=docker.io/<user>/eventflow@sha256:<digest>
export DATABASE_URL='postgresql+psycopg://<user>:<password>@<host>:5432/eventflow?sslmode=require'
export JWT_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
export ALERT_EMAIL=<you@example.com>        # optional
scripts/deploy-azure.sh                      # runs what-if, asks for confirmation, then deploys
```

Manual equivalent:

```bash
az deployment group what-if -g rg-eventflow -f infra/main.bicep -p containerImage=$PUBLIC_IMAGE databaseUrl="$DATABASE_URL" jwtSecret="$JWT_SECRET"
az deployment group create  -g rg-eventflow -f infra/main.bicep -p containerImage=$PUBLIC_IMAGE databaseUrl="$DATABASE_URL" jwtSecret="$JWT_SECRET" alertEmail=<email>
```

Use `infra/main.parameters.example.json` as a starting file for non-secret parameters (copy it, do not commit real values); secrets stay on the command line. The template defaults to the mandatory 0.25 vCPU / 0.5Gi / min 0 / max 5, HTTP concurrency rule 10, startup/liveness/readiness probes, a Log Analytics workspace (retention 30 days, 0.5 GB/day cap), a system-assigned identity with Monitoring Reader on the app only, and an optional 5xx metric alert. The alert's metric and dimension names (`Requests`, `statusCodeCategory`) must be verified in the portal before relying on it.

Do not run the baseline script and the Bicep deployment against the same app name unless you intend Bicep to take over (same names, so Bicep updates the existing resources).

Optional budget (notifies only, does not cap spending): `az deployment group create -g rg-eventflow -f infra/budget.bicep -p contactEmail=<email> amount=10`.

## 6. Database options

| Option | Cost | Boundary and notes |
|---|---|---|
| Azure Database for PostgreSQL Flexible Server, Burstable B1ms, v16, 32 GB (`infra/postgres.bicep`) | Billed while the server runs (check current pricing for your region; it can be stopped manually, Azure restarts a stopped server after 7 days) | Public access with the special `0.0.0.0` rule means any Azure-hosted client can reach the TCP endpoint. Protection is TLS (`require_secure_transport=on`) plus a strong password. This is not a private database. Private access needs VNet integration (extra cost/complexity). 7-day backups, no geo-redundancy, no HA |
| External free Postgres (for example Neon free tier) | Free tier, subject to provider limits | Provider-managed TLS and passwords; check its scale-to-zero behaviour (adds latency after idle) and IP allow-list options. Data leaves Azure |

```bash
az deployment group create -g rg-eventflow -f infra/postgres.bicep -p serverName=<unique-name> adminPassword='<strong password>'
# output: host. Build the URL, always with sslmode=require:
# postgresql+psycopg://efadmin:<password>@<host>:5432/eventflow?sslmode=require
```

**Decision (D9, 2026-11-29): Neon free tier, project `eventflow`, region AWS Asia Pacific 1 (Singapore), created in the Neon console.** Use the **direct** (non-pooler) connection string from Neon → Connect. The app accepts Neon's `postgresql://...?sslmode=require&channel_binding=require` URL as-is and rewrites the scheme to `postgresql+psycopg://`. Direct connections are recommended because psycopg prepares statements server-side, and the per-replica pool is small (5 + 2 overflow, so at most 35 connections at 5 replicas). Neon suspends idle compute after about 5 minutes, so the first query after idle is slower. The public endpoint is protected by TLS and a password, not by private networking. Never claim backups work until a restore has been tested.

## 7. Resource limits check (mandatory evidence)

```bash
az containerapp show -n ca-eventflow -g rg-eventflow --query "properties.template.containers[0].resources" -o json
# expect cpu 0.25, memory 0.5Gi
az containerapp show -n ca-eventflow -g rg-eventflow --query "properties.template.scale" -o json
# expect minReplicas 0 and maxReplicas as configured; rules include the http concurrency rule (Bicep path)
az containerapp show -n ca-eventflow -g rg-eventflow --query "{mode:properties.configuration.activeRevisionsMode, ingress:properties.configuration.ingress.external, port:properties.configuration.ingress.targetPort, allowInsecure:properties.configuration.ingress.allowInsecure}" -o json
az containerapp env show -n cae-eventflow -g rg-eventflow --query "properties.workloadProfiles" -o json   # Consumption
az containerapp revision list -n ca-eventflow -g rg-eventflow -o table
```

`scripts/evidence-capture.sh` captures these, with secret values removed, into `docs/evidence/azure/`.

## 8. Migrations and seeding

Migrations are a controlled step, never run on every replica (DECISIONS D6; keep `RUN_MIGRATIONS_ON_START=false`). Migrations must be backwards compatible with the currently serving revision.

Option A, one-off from your machine (the database must accept your IP; with the Azure-services firewall rule you additionally need a temporary rule for your IP):

```bash
DATABASE_URL='postgresql+psycopg://...?sslmode=require' python -m app.migrate     # from backend/
DATABASE_URL=... SEED_DEMO_PASSWORD=<strong> python -m app.seed
```

Option B, a manually triggered Container Apps Job using the same image (also used by the release workflow when the repository variable `AZURE_MIGRATE_JOB` is set to the job name):

```bash
az containerapp job create -n eventflow-migrate -g rg-eventflow --environment cae-eventflow \
  --trigger-type Manual --replica-timeout 600 --replica-retry-limit 0 --replica-completion-count 1 --parallelism 1 \
  --image docker.io/<user>/eventflow@sha256:<digest> --cpu 0.25 --memory 0.5Gi \
  --command "python" "-m" "app.migrate" \
  --secrets database-url="$DATABASE_URL" --env-vars DATABASE_URL=secretref:database-url
az containerapp job start -n eventflow-migrate -g rg-eventflow
az containerapp job execution list -n eventflow-migrate -g rg-eventflow -o table
az containerapp job logs show -n eventflow-migrate -g rg-eventflow --container eventflow-migrate    # verify flags with --help
```

Seeding is demo-only: run `python -m app.seed` the same way (a second job with `--command "python" "-m" "app.seed"` and `SEED_DEMO_PASSWORD` as a secret), once. Do not publish the seeded passwords.

## 9. Logs, KQL and operational queries

```bash
az containerapp logs show -n ca-eventflow -g rg-eventflow --type console --tail 50
az containerapp logs show -n ca-eventflow -g rg-eventflow --type system  --tail 50
az containerapp logs show -n ca-eventflow -g rg-eventflow --type console --follow
```

Log Analytics (Logs blade of the workspace `log-eventflow`; there is ingestion delay of a few minutes). Column names below are the standard `ContainerAppConsoleLogs_CL` / `ContainerAppSystemLogs_CL` ones; the JSON field names (`status`, `route`, `duration_ms`) must match the backend's actual log format, so check one raw `Log_s` first.

```kusto
// last console lines
ContainerAppConsoleLogs_CL
| where ContainerAppName_s == 'ca-eventflow'
| order by TimeGenerated desc
| project TimeGenerated, RevisionName_s, Log_s
| take 50

// p95 request duration and 5xx count by revision, 5 minute bins
ContainerAppConsoleLogs_CL
| where ContainerAppName_s == 'ca-eventflow' and Log_s startswith '{'
| extend j = parse_json(Log_s)
| where isnotnull(j.duration_ms)
| summarize requests = count(),
            p95_ms = percentile(todouble(j.duration_ms), 95),
            errors_5xx = countif(toint(j.status) >= 500)
    by RevisionName_s, bin(TimeGenerated, 5m)
| order by TimeGenerated desc

// system events: scaling, probe failures, restarts
ContainerAppSystemLogs_CL
| where ContainerAppName_s == 'ca-eventflow'
| project TimeGenerated, RevisionName_s, Reason_s, Type_s, Log_s
| order by TimeGenerated desc
| take 100
```

Azure metrics (Portal > Container App > Metrics): Requests (split by status code category and revision), Replica Count, CPU Usage, Memory Working Set Bytes, Restart Count. Verify names in the portal.

## 10. Canary, traffic split and rollback

`scripts/canary.sh` (flags need verification against `az containerapp --help`):

```bash
scripts/canary.sh multi                                   # multiple revision mode (or deploy Bicep with revisionMode=Multiple)
scripts/canary.sh deploy-v2 docker.io/<user>/eventflow@sha256:<v2 digest> v2   # new revision at 0%
scripts/canary.sh labels ca-eventflow--<stable> ca-eventflow--v2               # optional revision-specific URLs
scripts/canary.sh split ca-eventflow--<stable> ca-eventflow--v2 20
scripts/canary.sh observe https://<fqdn> 100              # tally /api/system/info by revision
scripts/canary.sh split ca-eventflow--<stable> ca-eventflow--v2 50
scripts/canary.sh promote ca-eventflow--v2
scripts/canary.sh rollback ca-eventflow--<stable>         # 100% back, no rebuild
scripts/canary.sh deactivate ca-eventflow--v2             # after the exercise, to avoid cost
```

Sample counts are small, so observed ratios will not be exact. Both revisions share one database: schema changes must stay compatible with both. The release workflow also rolls back automatically on a failed smoke test: in single mode it redeploys the previous image, in multiple mode it moves traffic back to the previous revision.

## 11. Cost-control checklist

- Keep 0.25 vCPU / 0.5Gi, min replicas 0, max replicas at most 5; keep the HTTP rule at 10.
- Log Analytics: retention 30 days (the minimum for this SKU), daily cap 0.5 GB (`logDailyQuotaGb`); disable the workspace with `enableLogAnalytics=false` if unneeded.
- Stop the database when idle if you use Azure PG (or choose a free external provider). Remember storage and backups still bill.
- Create the budget (`infra/budget.bicep`): it only emails at 50/80/100%.
- Deactivate old revisions after canary tests. Close dashboards and stop pollers before the idle experiment.
- Use bounded k6 runs only (`load-tests/README.md`). Tag everything `project=eventflow` and use Cost Analysis.
- Verify current pricing and free grants for your region before quoting any numbers; do not publish estimated savings as measured.
- Cleanup when finished: `scripts/evidence-capture.sh` first, then `scripts/cleanup-azure.sh` (asks you to type the resource group name).

## 12. CI/CD with GitHub Actions and OIDC

1. Workflows: `.github/workflows/ci.yml` (PRs and main; lint, tests, build, Docker build + smoke, Trivy, gitleaks) and `release.yml` (tag `vX.Y.Z`: reuse CI, build and push by digest with provenance and SBOM, Trivy on the pushed digest, deploy with approval, smoke test, auto-rollback).
2. Create the identity (no client secret; Contributor only on the resource group, which must exist):
   `GITHUB_REPO=<owner>/<repo> scripts/create-oidc-identity.sh`
3. Repository **secrets**: `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN` (a scoped access token for the one repository, not your password).
4. Repository **variables**: `AZURE_RG`, `AZURE_APP_NAME` (for example `ca-eventflow`), `DOCKERHUB_REPO` (`<user>/eventflow`), optional `AZURE_MIGRATE_JOB`.
5. Settings > Environments > create `production`, add required reviewers (the approval gate). The federated credential subject is `repo:<owner>/<repo>:environment:production`, so only jobs using that environment can log in to Azure.
6. Settings > Actions: require approval for workflows from outside collaborators; the deploy jobs are also skipped on forks.
7. Release: `git tag v0.2.0 && git push origin v0.2.0`, or run the workflow manually with a `version` input. Images get the tags `<version>` and `sha-<short>`, never `latest`. The deploy uses the digest.
8. The previous revision stays available for rollback. The deploy job prints the previous revision and version.

Action versions (`aquasecurity/trivy-action@0.28.0`, `docker/*@v3/v5/v6`, `azure/login@v2`, gitleaks) were written from memory: check for current releases and pin by commit SHA for a stricter supply chain.

## 13. Validation performed in the authoring sandbox

Static only. See the report that accompanied these files for the exact commands: `bash -n` and `shellcheck` on scripts, `actionlint` on workflows, `yamllint`, `docker compose config -q`, `bicep build` on the three templates, `k6 inspect`/`k6 run` of the scripts against a local mock server. Not validated: any `docker build`, registry push, `az` command, Bicep deployment or what-if, GitHub Actions execution, Trivy scan.
