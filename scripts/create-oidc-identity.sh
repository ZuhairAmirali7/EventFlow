#!/usr/bin/env bash
# Create an Entra ID app registration with a GitHub OIDC federated credential (no client secret)
# and grant it Contributor on ONLY the EventFlow resource group.
# Status: implementation-ready, not yet executed. Needs rights to create app registrations and role assignments.
# Required env: GITHUB_REPO (owner/repo). Optional: RG, APP_DISPLAY_NAME, GH_ENVIRONMENT (production)
set -euo pipefail

: "${GITHUB_REPO:?set GITHUB_REPO=owner/repo}"
RG="${RG:-rg-eventflow}"
NAME="${APP_DISPLAY_NAME:-eventflow-github-deploy}"
GH_ENV="${GH_ENVIRONMENT:-production}"

az account show -o none || { echo "Run az login first" >&2; exit 1; }
SUB_ID="$(az account show --query id -o tsv)"
TENANT_ID="$(az account show --query tenantId -o tsv)"
RG_ID="$(az group show -n "$RG" --query id -o tsv)"   # the group must already exist

APP_ID="$(az ad app create --display-name "$NAME" --query appId -o tsv)"
az ad sp create --id "$APP_ID" -o none

fic="$(mktemp)"
trap 'rm -f "$fic"' EXIT
cat > "$fic" <<JSON
{
  "name": "github-${GH_ENV}",
  "issuer": "https://token.actions.githubusercontent.com",
  "subject": "repo:${GITHUB_REPO}:environment:${GH_ENV}",
  "description": "GitHub Actions deploy to ${GH_ENV}",
  "audiences": ["api://AzureADTokenExchange"]
}
JSON
az ad app federated-credential create --id "$APP_ID" --parameters "$fic" -o none

# Role assignment can lag behind service principal creation; retry briefly.
for attempt in 1 2 3 4 5; do
  if az role assignment create --assignee "$APP_ID" --role Contributor --scope "$RG_ID" -o none 2>/dev/null; then
    break
  fi
  echo "waiting for service principal propagation ($attempt)..."
  sleep 10
done

echo
echo "Add these as GitHub repository SECRETS (Settings > Secrets and variables > Actions):"
echo "  AZURE_CLIENT_ID=$APP_ID"
echo "  AZURE_TENANT_ID=$TENANT_ID"
echo "  AZURE_SUBSCRIPTION_ID=$SUB_ID"
echo "Add as repository VARIABLES: AZURE_RG=$RG  AZURE_APP_NAME=<container app name>  DOCKERHUB_REPO=<user>/eventflow  (optional AZURE_MIGRATE_JOB)"
echo "Federated subject: repo:${GITHUB_REPO}:environment:${GH_ENV}  (the job must use that environment)"
echo "Role: Contributor scoped to $RG only."
