#!/usr/bin/env bash
# Deploy the EventFlow SIEM/SOAR extension (Microsoft Sentinel + Logic Apps) into the EXISTING
# rg-eventflow / log-eventflow. Idempotent; safe to re-run. Runs from Azure Cloud Shell or any
# machine with az CLI (bicep is compiled automatically by az).
#
#   NOTIFY_EMAIL=you@example.com ./scripts/deploy-security.sh [whatif|deploy]
#
# Cost: see docs/security/SECURITY_COST_REPORT.md (Sentinel 31-day free trial, then per-GB;
# Logic Apps Consumption per action). Creates NO Defender plans and NO premium connectors.
set -euo pipefail

RG="${RG:-rg-eventflow}"
WS="${WS:-log-eventflow}"
LOCATION="${LOCATION:-centralindia}"
NOTIFY_EMAIL="${NOTIFY_EMAIL:?set NOTIFY_EMAIL (mailbox that receives security notifications)}"
DAILY_CAP_GB="${DAILY_CAP_GB:-0.1}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
MODE="${1:-deploy}"

echo "==> Providers"
for p in Microsoft.SecurityInsights Microsoft.OperationsManagement Microsoft.Logic Microsoft.Web; do
  az provider register -n "$p" -o none
done
for p in Microsoft.SecurityInsights Microsoft.Logic Microsoft.Web; do
  until [ "$(az provider show -n "$p" --query registrationState -o tsv)" = "Registered" ]; do
    echo "   waiting for $p"; sleep 10
  done
done

WS_ID="$(az monitor log-analytics workspace show -g "$RG" -n "$WS" --query id -o tsv)"
WS_CID="$(az monitor log-analytics workspace show -g "$RG" -n "$WS" --query customerId -o tsv)"
SENTINEL_SP="$(az ad sp show --id 98785600-1bb7-4fb9-b9fa-19afe2c8a360 --query id -o tsv)"
echo "workspace: $WS_ID"
echo "Azure Security Insights SP: $SENTINEL_SP"

if [ "$MODE" = "whatif" ]; then
  az deployment sub what-if -l "$LOCATION" -f "$HERE/infra/security/activity-log.bicep" -p workspaceId="$WS_ID"
  az deployment group what-if -g "$RG" -f "$HERE/infra/security/sentinel.bicep" \
    -p notificationEmail="$NOTIFY_EMAIL" sentinelServicePrincipalObjectId="$SENTINEL_SP"
  exit 0
fi

echo "==> Cost guard: workspace daily cap ${DAILY_CAP_GB} GB"
az monitor log-analytics workspace update -g "$RG" -n "$WS" --quota "$DAILY_CAP_GB" -o none

echo "==> Azure Activity log -> $WS (free data source)"
az deployment sub create -n eventflow-activity-log -l "$LOCATION" \
  -f "$HERE/infra/security/activity-log.bicep" -p workspaceId="$WS_ID" -o none

echo "==> Waiting for the AzureActivity table to receive data (needed by analytics rule 3)"
for _ in $(seq 1 40); do
  n="$(az rest --method post --url "https://api.loganalytics.io/v1/workspaces/$WS_CID/query" \
        --resource https://api.loganalytics.io --body '{"query":"AzureActivity | take 1 | count"}' \
        --query 'tables[0].rows[0][0]' -o tsv 2>/dev/null || echo 0)"
  [ "${n:-0}" -gt 0 ] && { echo "   AzureActivity present"; break; }
  echo "   not yet (Activity log ingestion can take 5-15 minutes)"; sleep 30
done

echo "==> Sentinel, analytics rules, playbook, automation rule, workbook"
az deployment group create -n eventflow-sentinel -g "$RG" -f "$HERE/infra/security/sentinel.bicep" \
  -p notificationEmail="$NOTIFY_EMAIL" sentinelServicePrincipalObjectId="$SENTINEL_SP" \
  --query properties.outputs -o jsonc

cat <<'EOF'

Next (manual, once): authorise the Office 365 Outlook API connection
  Portal > rg-eventflow > office365-eventflow > Edit API connection > Authorize > Save
See docs/security/CHROME_AGENT_HANDOFF.md.
EOF
