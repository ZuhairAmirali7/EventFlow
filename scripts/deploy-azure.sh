#!/usr/bin/env bash
# Deploy EventFlow with Bicep (infra/main.bicep).
# Status: implementation-ready, not yet executed against a real subscription.
#
# Required env: PUBLIC_IMAGE, DATABASE_URL, JWT_SECRET, AZURE_REGION (unless RG already exists)
# Optional env: RG (default rg-eventflow), ALERT_EMAIL, APP_VERSION, REVISION_MODE (Single|Multiple),
#               SKIP_WHATIF=1, YES=1 (skip confirmation)
# Secrets are passed to az through the environment of this process only, never written to disk.
set -euo pipefail

RG="${RG:-rg-eventflow}"
APP_VERSION="${APP_VERSION:-0.1.0}"
REVISION_MODE="${REVISION_MODE:-Single}"
ALERT_EMAIL="${ALERT_EMAIL:-}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATE="$HERE/../infra/main.bicep"

: "${PUBLIC_IMAGE:?set PUBLIC_IMAGE, e.g. docker.io/USER/eventflow@sha256:...}"
: "${DATABASE_URL:?set DATABASE_URL (postgresql+psycopg://user:pass@host:5432/db?sslmode=require)}"
: "${JWT_SECRET:?set JWT_SECRET (long random string)}"

command -v az >/dev/null || { echo "Azure CLI (az) not found" >&2; exit 1; }
if ! az account show -o none 2>/dev/null; then
  echo "Not logged in. Run: az login" >&2
  exit 1
fi
echo "Subscription: $(az account show --query '{name:name,id:id}' -o tsv)"

if ! az group show -n "$RG" -o none 2>/dev/null; then
  : "${AZURE_REGION:?resource group $RG does not exist; set AZURE_REGION to create it}"
fi

echo "Registering resource providers (idempotent)"
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait
az extension add --name containerapp --upgrade --only-show-errors

if ! az group show -n "$RG" -o none 2>/dev/null; then
  az group create -n "$RG" -l "$AZURE_REGION" --tags project=eventflow environment=demo -o none
  echo "Created resource group $RG in $AZURE_REGION"
fi

params=(
  containerImage="$PUBLIC_IMAGE"
  appVersion="$APP_VERSION"
  revisionMode="$REVISION_MODE"
  databaseUrl="$DATABASE_URL"
  jwtSecret="$JWT_SECRET"
  alertEmail="$ALERT_EMAIL"
)

if [ "${SKIP_WHATIF:-0}" != "1" ]; then
  echo "== what-if =="
  az deployment group what-if -g "$RG" -f "$TEMPLATE" --parameters "${params[@]}"
fi

if [ "${YES:-0}" != "1" ]; then
  read -r -p "Create/update resources in resource group '$RG' now? This may incur cost. [y/N] " ans
  case "$ans" in y|Y|yes|YES) ;; *) echo "Aborted."; exit 1 ;; esac
fi

az deployment group create -g "$RG" -n "eventflow-$(date -u +%Y%m%d%H%M%S)" -f "$TEMPLATE" \
  --parameters "${params[@]}" --query properties.outputs -o json > /tmp/eventflow-outputs.json
FQDN="$(python3 -c 'import json; print(json.load(open("/tmp/eventflow-outputs.json"))["fqdn"]["value"])')"
APP="$(python3 -c 'import json; print(json.load(open("/tmp/eventflow-outputs.json"))["appName"]["value"])')"
rm -f /tmp/eventflow-outputs.json

echo
echo "Deployed. URL: https://$FQDN"
echo
echo "Verification commands:"
cat <<VERIFY
  az containerapp show -n $APP -g $RG --query "properties.template.containers[0].resources" -o json
  az containerapp show -n $APP -g $RG --query "properties.template.scale" -o json
  az containerapp revision list -n $APP -g $RG -o table
  az containerapp logs show -n $APP -g $RG --type console --tail 50
  az containerapp logs show -n $APP -g $RG --type system --tail 50
  scripts/smoke.sh https://$FQDN --retries 6
VERIFY
echo
echo "Database migrations are NOT run by this template. See docs/DEPLOYMENT.md section 8."
