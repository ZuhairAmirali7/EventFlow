#!/usr/bin/env bash
# Task 14 mandatory baseline using plain Azure CLI (MASTER_PLAN section 8.1).
# Status: implementation-ready, not yet executed. Verify flags against `az containerapp --help`.
#
# Required env: AZURE_REGION, PUBLIC_IMAGE (docker.io/USER/eventflow:TAG or @sha256 digest)
# Optional env: DATABASE_URL (stored as a Container Apps secret), JWT_SECRET, RG, ENV_NAME, APP_NAME, MAX_REPLICAS, YES=1
set -euo pipefail

RG="${RG:-rg-eventflow}"
ENV_NAME="${ENV_NAME:-cae-eventflow}"
APP_NAME="${APP_NAME:-ca-eventflow}"
MAX_REPLICAS="${MAX_REPLICAS:-3}"
: "${AZURE_REGION:?set AZURE_REGION}"
: "${PUBLIC_IMAGE:?set PUBLIC_IMAGE}"

az account show -o none || { echo "Run az login first" >&2; exit 1; }
az extension add --name containerapp --upgrade --only-show-errors
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait

if [ "${YES:-0}" != "1" ]; then
  read -r -p "Create $RG / $ENV_NAME / $APP_NAME in $AZURE_REGION? [y/N] " ans
  case "$ans" in y|Y|yes|YES) ;; *) echo "Aborted."; exit 1 ;; esac
fi

az group create --name "$RG" --location "$AZURE_REGION" --tags project=eventflow environment=demo -o none
az containerapp env create --name "$ENV_NAME" --resource-group "$RG" --location "$AZURE_REGION" \
  --tags project=eventflow environment=demo -o none

secret_args=()
if [ -n "${DATABASE_URL:-}" ]; then
  secret_list=("database-url=${DATABASE_URL}")
  env_list=("DATABASE_URL=secretref:database-url" "APP_ENV=demo" "LOG_LEVEL=info")
  if [ -n "${JWT_SECRET:-}" ]; then
    secret_list+=("jwt-secret=${JWT_SECRET}")
    env_list+=("JWT_SECRET=secretref:jwt-secret")
  fi
  secret_args=(--secrets "${secret_list[@]}" --env-vars "${env_list[@]}")
else
  echo "DATABASE_URL not set: deploying without a database (liveness works, readiness will report database error)."
fi

az containerapp create --name "$APP_NAME" --resource-group "$RG" \
  --environment "$ENV_NAME" --image "$PUBLIC_IMAGE" \
  --ingress external --target-port 8080 \
  --cpu 0.25 --memory 0.5Gi --min-replicas 0 --max-replicas "$MAX_REPLICAS" \
  --tags project=eventflow environment=demo \
  ${secret_args[@]+"${secret_args[@]}"} -o none

FQDN="$(az containerapp show -n "$APP_NAME" -g "$RG" --query properties.configuration.ingress.fqdn -o tsv)"
echo "URL: https://$FQDN"
echo "Verify:"
echo "  az containerapp show -n $APP_NAME -g $RG --query \"{cpu:properties.template.containers[0].resources.cpu,memory:properties.template.containers[0].resources.memory,min:properties.template.scale.minReplicas,max:properties.template.scale.maxReplicas}\" -o json"
echo "  curl -fsS https://$FQDN/health/live"
echo "  az containerapp logs show -n $APP_NAME -g $RG --type console --tail 50"
