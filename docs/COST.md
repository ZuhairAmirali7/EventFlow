# EventFlow cost model and governance

Status as of 2026-11-29: this is a **model**, not a bill. No billable resource other than the empty resource group exists, and nothing has been deployed. Quantities are arithmetic from configured values. Prices that were not read from the official page are left as `<TO FILL: rate>` placeholders; look them up on the official Azure pricing pages for the Southeast Asia region (and re-check the free grant) before quoting any amount.

## 1. Context

| Item | Value |
|---|---|
| Subscription | "Azure for Students" |
| Credit at start | $84.04 of $100 remaining |
| Approved project budget | $10 (approved by the student) |
| Region | Southeast Asia |
| Resource group | `rg-eventflow`, tags `project=eventflow`, `environment=demo` (created, otherwise empty) |
| Database | Neon free-tier Postgres, Singapore (outside Azure, not billed by Azure) |
| Registry | Docker Hub public repository (free for public images) |
| CI/CD | GitHub Actions (free for public repositories) |

Unrelated costs: the student's existing Task 9 VM disk and public IP address live outside `rg-eventflow` and keep billing independently. They are not part of this project's budget but do draw from the same credit. Check them in Cost Analysis and delete them if no longer needed (not touched by anything in this repository).

## 2. Azure Container Apps (Consumption) compute

Free grant (from Microsoft's Container Apps pricing page, checked 2026-11-29; it is subscription-wide and can change):

| Resource | Free per subscription per month |
|---|---|
| vCPU-seconds | 180,000 |
| GiB-seconds | 360,000 |
| Requests | 2,000,000 |

Replica-hour arithmetic at 0.25 vCPU and 0.5 GiB per replica:

- vCPU: 180,000 / 0.25 = 720,000 replica-seconds = 200 replica-hours.
- Memory: 360,000 / 0.5 = 720,000 replica-seconds = 200 replica-hours.
- Both grants are exhausted together at about 200 replica-hours per month (active-replica billing; idle-rate and active-rate details must be read from the pricing page: `<TO FILL: active vs idle rate semantics from the official page>`).

Note that the grant is shared with anything else in the subscription that uses Container Apps.

### 2.1 Scenarios

| Scenario | Assumption | vCPU-s / month | GiB-s / month | Over free grant? |
|---|---|---|---|---|
| Always-on comparison | 1 replica x 0.25 vCPU x 0.5 GiB x 730 h | 0.25 x 730 x 3600 = 657,000 | 0.5 x 730 x 3600 = 1,314,000 | vCPU: 657,000 - 180,000 = 477,000 billable; memory: 1,314,000 - 360,000 = 954,000 billable |
| Always-on, 5 replicas (not planned) | 5 x the row above | 3,285,000 | 6,570,000 | Far over |
| Demo (scale to zero) | `<TO FILL: measured replica-hours from Azure metrics or the Cost Analysis export>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` |
| Load test | `<TO FILL: replicas x minutes during the k6 run>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` |

Formula for the always-on cost (fill the rates from the official page, same currency and region):

```
compute_cost = (billable_vCPU_seconds x <TO FILL rate per vCPU-second>)
             + (billable_GiB_seconds  x <TO FILL rate per GiB-second>)
             + (billable_requests / 1,000,000 x <TO FILL rate per million requests>)   # only above 2 million
```

For the always-on row: billable vCPU-seconds 477,000 and billable GiB-seconds 954,000; requests are assumed to stay below the 2 million free requests. Do not publish "savings" until the demo row contains a measured replica-hour figure; label any comparison an estimate and state the assumptions.

With scale to zero and a short demo, replica-hours are expected to be small compared with the 200 replica-hour grant, but that is a hypothesis until measured.

## 3. Log Analytics

| Item | Value |
|---|---|
| Workspace | `log-eventflow`, SKU `PerGB2018` |
| Retention | 30 days (minimum for the SKU; `logRetentionDays`) |
| Daily ingestion cap | 0.5 GB per day (`logDailyQuotaGb`, set in `infra/main.bicep`); data above the cap is dropped for the rest of the day, so evidence logs can be lost during a very busy test |
| Rate | `<TO FILL: $ per GB ingested, Southeast Asia, and the monthly free allowance if any>` |
| Worst-case daily ingestion | 0.5 GB |
| Worst-case monthly ingestion | 0.5 GB x 30 = 15 GB, cost = `15 x <TO FILL rate>` (upper bound, not an estimate of actual use) |

The app writes one JSON line per request; a k6 run produces many lines, so the cap is the cost guard. Set `enableLogAnalytics=false` to remove the workspace if it is not needed.

## 4. Other components

| Component | Cost | Notes |
|---|---|---|
| Neon free tier | $0 while within the provider's free limits | Limits (storage, compute hours, connections, idle suspend) are set by Neon and may change: `<TO FILL: limits read from neon.com pricing on the day>`. Idle suspend adds latency to the first query |
| Docker Hub | $0 for a public repository | Pull-rate limits apply to anonymous pulls; Azure pulls by digest |
| GitHub Actions | $0 for public repositories | A private repository would consume the free-minutes quota |
| Alert rule, action group | `<TO FILL: metric alert rule price and email notification price from the Azure Monitor pricing page>` | Optional (`alertEmail` parameter) |
| Egress / bandwidth | `<TO FILL: first free GB and rate>` | Expected tiny; check Cost Analysis |
| Azure PostgreSQL Flexible Server | Not used | Alternative in `infra/postgres.bicep`; billed while running, so it is not part of this plan |

## 5. Budget and alerts

- Approved ceiling: $10. `infra/budget.bicep` creates a monthly budget `budget-eventflow` with e-mail notifications at **50%, 80% and 100%** ($5, $8, $10). A budget **only notifies**; it does not stop spending. Status: implementation-ready, NOT YET EXECUTED (needs Cost Management permissions).
- Command: `az deployment group create -g rg-eventflow -f infra/budget.bicep -p contactEmail=<email> amount=10`
- Cost data lags by hours; check Cost Analysis filtered by tag `project=eventflow` and by resource group after each experiment.
- Keep the bounded settings: max replicas 5, bounded k6 stages, Log Analytics cap, old revisions deactivated.

Stop immediately: Ctrl-C the k6 run; `az containerapp update -n ca-eventflow -g rg-eventflow --max-replicas 1`; or delete the resource group.

## 6. Cleanup procedure

1. Capture evidence first: `scripts/evidence-capture.sh`, KQL results, portal screenshots (sanitised).
2. Deactivate unused revisions (`scripts/canary.sh deactivate <revision>`) during the project to avoid idle cost.
3. Delete everything created by this project: `scripts/cleanup-azure.sh` (lists the resources, requires typing `rg-eventflow`, then `az group delete --no-wait`). Confirm with `az group exists -n rg-eventflow` (note: this removes the resource group, so recreate it if you need to deploy again).
4. Delete the Neon project (or at least rotate the password), revoke the Docker Hub access token, remove the GitHub OIDC federated credential and app registration, and delete the Docker Hub repository if desired.
5. Review the student's other resources (the Task 9 VM disk and public IP) separately in Cost Analysis; they are outside `rg-eventflow` and this cleanup does not touch them.

## 7. Actual cost record (TO FILL)

| Date | Source (Cost Analysis, filtered `project=eventflow`) | Container Apps | Log Analytics | Other | Total |
|---|---|---|---|---|---|
| `<TO FILL>` | `<TO CAPTURE: screenshot / export>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` | `<TO FILL>` |

Credit remaining at the end: `<TO FILL>` (started at $84.04).
