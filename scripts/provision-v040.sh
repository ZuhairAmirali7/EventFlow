#!/usr/bin/env bash
# EventFlow v0.4.0 demo enhancements: provision Azure resources from Cloud Shell (bash).
# Idempotent: safe to re-run. Everything goes in centralindia with project/environment tags.
#
#   bash provision-v040.sh infra     # storage, queue, blob, Key Vault (+secrets), APM workspace + App Insights,
#                                    # Flex Function App, runtime/GitHub identities and role assignments
#   bash provision-v040.sh policy    # tag governance: inherit project/environment (Modify) + require 'owner' (Deny)
#   bash provision-v040.sh show      # print the names/IDs the app, GitHub and the demo need
#
# Secrets are piped from the existing Container App secrets straight into Key Vault: never printed.
set -euo pipefail

STAGE="${1:-show}"
RG="${RG:-rg-eventflow}"
LOC="${LOC:-centralindia}"
APP="${APP:-ca-eventflow}"
REPO="${REPO:-ZuhairAmirali7/EventFlow}"
GH_ENV="${GH_ENV:-production}"
OWNER_TAG="${OWNER_TAG:-zuhair}"
TAGS=(project=eventflow environment=demo)

az config set extension.use_dynamic_install=yes_without_prompt core.only_show_errors=true >/dev/null 2>&1 || true
SUB_ID="$(az account show --query id -o tsv)"
TENANT_ID="$(az account show --query tenantId -o tsv)"
SFX="$(printf '%s' "$SUB_ID" | md5sum | cut -c1-6)"
ST="${ST:-stevflow${SFX}}"
KV="${KV:-kv-eventflow-${SFX}}"
FUNC="${FUNC:-func-eventflow-tix-${SFX}}"
LAW_APM="log-eventflow-apm"
APPI="appi-eventflow"
QUEUE="ticket-requests"
CONTAINER="tickets"
RG_ID="$(az group show -n "$RG" --query id -o tsv)"

say() { printf '\n\033[1;33m== %s\033[0m\n' "$*"; }

# Retry a command while new identities/roles propagate.
retry() {
  local n=0
  until "$@"; do
    n=$((n + 1))
    if [ "$n" -ge 8 ]; then echo "giving up after $n attempts: $*" >&2; return 1; fi
    echo "  ...waiting for propagation ($n)"; sleep 15
  done
}

assign() { # assign <principalId> <role> <scope>
  local exists
  exists="$(az role assignment list --assignee "$1" --role "$2" --scope "$3" --query "length(@)" -o tsv 2>/dev/null || echo 0)"
  if [ "${exists:-0}" = "0" ]; then
    retry az role assignment create --assignee-object-id "$1" --assignee-principal-type ServicePrincipal \
      --role "$2" --scope "$3" -o none
  fi
  echo "  role ok: $2"
}

runtime_identity() {
  az identity list --query "[?name=='id-eventflow-runtime'] | [0].$1" -o tsv
}

infra() {
  say "1/7 Register Microsoft.KeyVault (free)"
  az provider register --namespace Microsoft.KeyVault --wait -o none

  say "2/7 Storage account $ST (queue + private blob)"
  if ! az storage account show -n "$ST" -g "$RG" -o none 2>/dev/null; then
    az storage account create -n "$ST" -g "$RG" -l "$LOC" --sku Standard_LRS --kind StorageV2 \
      --allow-blob-public-access false --min-tls-version TLS1_2 --https-only true --tags "${TAGS[@]}" -o none
  fi
  ST_ID="$(az storage account show -n "$ST" -g "$RG" --query id -o tsv)"
  az storage account blob-service-properties update -n "$ST" -g "$RG" --enable-versioning true \
    --enable-delete-retention true --delete-retention-days 7 \
    --enable-container-delete-retention true --container-delete-retention-days 7 -o none
  az storage container-rm create --storage-account "$ST" -g "$RG" -n "$CONTAINER" --public-access off -o none 2>/dev/null || true
  az storage queue create --account-name "$ST" -n "$QUEUE" --auth-mode login -o none 2>/dev/null \
    || az rest --method put --url "https://management.azure.com${ST_ID}/queueServices/default/queues/${QUEUE}?api-version=2023-05-01" --body '{}' -o none
  cat > /tmp/lifecycle.json <<'JSON'
{"rules":[{"enabled":true,"name":"tickets-cool-then-delete","type":"Lifecycle","definition":{
  "filters":{"blobTypes":["blockBlob"],"prefixMatch":["tickets/"]},
  "actions":{"baseBlob":{"tierToCool":{"daysAfterModificationGreaterThan":30},"delete":{"daysAfterModificationGreaterThan":90}},
             "version":{"delete":{"daysAfterCreationGreaterThan":90}}}}}]}
JSON
  az storage account management-policy create --account-name "$ST" -g "$RG" --policy @/tmp/lifecycle.json -o none
  echo "  storage ok: public access off, versioning on, 7-day soft delete, lifecycle cool@30 delete@90"

  say "3/7 Key Vault $KV (Standard, RBAC)"
  if ! az keyvault show -n "$KV" -g "$RG" -o none 2>/dev/null; then
    az keyvault create -n "$KV" -g "$RG" -l "$LOC" --sku standard --enable-rbac-authorization true \
      --retention-days 7 --tags "${TAGS[@]}" -o none
  fi
  KV_ID="$(az keyvault show -n "$KV" -g "$RG" --query id -o tsv)"
  ME="$(az ad signed-in-user show --query id -o tsv)"
  if [ "$(az role assignment list --assignee "$ME" --role 'Key Vault Secrets Officer' --scope "$KV_ID" --query 'length(@)' -o tsv)" = "0" ]; then
    az role assignment create --assignee-object-id "$ME" --assignee-principal-type User \
      --role "Key Vault Secrets Officer" --scope "$KV_ID" -o none
  fi
  # Copy DATABASE_URL and JWT_SECRET from the Container App's secrets (values never displayed).
  for pair in DATABASE_URL:database-url JWT_SECRET:jwt-secret; do
    env_name="${pair%%:*}"; kv_name="${pair##*:}"
    ref="$(az containerapp show -n "$APP" -g "$RG" --query "properties.template.containers[0].env[?name=='$env_name'].secretRef | [0]" -o tsv)"
    if [ -z "$ref" ]; then echo "  WARNING: $env_name is not a secretRef on $APP; set $kv_name in Key Vault by hand"; continue; fi
    if az keyvault secret show --vault-name "$KV" -n "$kv_name" -o none 2>/dev/null; then echo "  secret exists: $kv_name"; continue; fi
    retry bash -c "az containerapp secret show -n '$APP' -g '$RG' --secret-name '$ref' --query value -o tsv | tr -d '\r\n' \
      | az keyvault secret set --vault-name '$KV' -n '$kv_name' --file /dev/stdin -o none"
    echo "  secret stored: $kv_name (from Container App secret '$ref')"
  done
  if ! az keyvault secret show --vault-name "$KV" -n chaos-token -o none 2>/dev/null; then
    openssl rand -hex 32 | tr -d '\n' | az keyvault secret set --vault-name "$KV" -n chaos-token --file /dev/stdin -o none
    echo "  secret stored: chaos-token (random, 256-bit)"
  fi

  say "4/7 APM workspace $LAW_APM (0.2 GB/day cap) + App Insights $APPI"
  if ! az monitor log-analytics workspace show -n "$LAW_APM" -g "$RG" -o none 2>/dev/null; then
    az monitor log-analytics workspace create -n "$LAW_APM" -g "$RG" -l "$LOC" --retention-time 30 \
      --quota 0.2 --tags "${TAGS[@]}" -o none
  fi
  LAW_APM_ID="$(az monitor log-analytics workspace show -n "$LAW_APM" -g "$RG" --query id -o tsv)"
  if ! az monitor app-insights component show --app "$APPI" -g "$RG" -o none 2>/dev/null; then
    az monitor app-insights component create --app "$APPI" -g "$RG" -l "$LOC" --kind web \
      --application-type web --workspace "$LAW_APM_ID" --tags "${TAGS[@]}" -o none
  fi
  if ! az keyvault secret show --vault-name "$KV" -n appinsights-connection-string -o none 2>/dev/null; then
    az monitor app-insights component show --app "$APPI" -g "$RG" --query connectionString -o tsv | tr -d '\r\n' \
      | az keyvault secret set --vault-name "$KV" -n appinsights-connection-string --file /dev/stdin -o none
  fi
  echo "  App Insights ok (connection string stored in Key Vault)"

  say "5/7 Flex Consumption Function App $FUNC (python, 512 MB, max 2 instances)"
  if ! az functionapp show -n "$FUNC" -g "$RG" -o none 2>/dev/null; then
    az functionapp create -n "$FUNC" -g "$RG" --storage-account "$ST" --flexconsumption-location "$LOC" \
      --runtime python --runtime-version 3.12 --instance-memory 512 --maximum-instance-count 2 \
      --app-insights "$APPI" --assign-identity '[system]' --tags "${TAGS[@]}" -o none \
    || az functionapp create -n "$FUNC" -g "$RG" --storage-account "$ST" --flexconsumption-location "$LOC" \
      --runtime python --runtime-version 3.11 --instance-memory 512 --maximum-instance-count 2 \
      --app-insights "$APPI" --assign-identity '[system]' --tags "${TAGS[@]}" -o none
  fi
  FUNC_PID="$(az functionapp identity show -n "$FUNC" -g "$RG" --query principalId -o tsv)"
  if [ -z "$FUNC_PID" ]; then FUNC_PID="$(az functionapp identity assign -n "$FUNC" -g "$RG" --query principalId -o tsv)"; fi
  az functionapp config appsettings set -n "$FUNC" -g "$RG" -o none --settings \
    "TicketStorage__queueServiceUri=https://${ST}.queue.core.windows.net" \
    "TicketStorage__blobServiceUri=https://${ST}.blob.core.windows.net" \
    "TICKET_QUEUE=${QUEUE}" "TICKET_CONTAINER=${CONTAINER}"
  assign "$FUNC_PID" "Storage Queue Data Contributor" "$ST_ID"
  assign "$FUNC_PID" "Storage Blob Data Contributor" "$ST_ID"

  say "6/7 Runtime identity id-eventflow-runtime: queue sender, blob reader, Key Vault secrets user"
  RT_PID="$(runtime_identity principalId)"
  if [ -z "$RT_PID" ]; then echo "  ERROR: id-eventflow-runtime not found" >&2; exit 1; fi
  assign "$RT_PID" "Storage Queue Data Message Sender" "${ST_ID}/queueServices/default/queues/${QUEUE}"
  assign "$RT_PID" "Storage Blob Data Reader" "${ST_ID}/blobServices/default/containers/${CONTAINER}"
  assign "$RT_PID" "Key Vault Secrets User" "$KV_ID"

  say "7/7 GitHub OIDC identity id-eventflow-github (no app registration needed)"
  if ! az identity show -n id-eventflow-github -g "$RG" -o none 2>/dev/null; then
    az identity create -n id-eventflow-github -g "$RG" -l "$LOC" --tags "${TAGS[@]}" -o none
  fi
  GH_PID="$(az identity show -n id-eventflow-github -g "$RG" --query principalId -o tsv)"
  if ! az identity federated-credential show --identity-name id-eventflow-github -g "$RG" -n "github-${GH_ENV}" -o none 2>/dev/null; then
    az identity federated-credential create --identity-name id-eventflow-github -g "$RG" -n "github-${GH_ENV}" \
      --issuer https://token.actions.githubusercontent.com \
      --subject "repo:${REPO}:environment:${GH_ENV}" --audiences api://AzureADTokenExchange -o none
  fi
  assign "$GH_PID" "Contributor" "$RG_ID"

  show
}

policy() {
  say "Policy: tag every existing resource with owner=$OWNER_TAG first (so the Deny cannot block updates/CD)"
  az resource list -g "$RG" --query "[].id" -o tsv | while read -r id; do
    az tag update --resource-id "$id" --operation Merge --tags "owner=$OWNER_TAG" -o none 2>/dev/null \
      && echo "  tagged: ${id##*/}" || echo "  skipped (no tag support): ${id##*/}"
  done

  def() { az policy definition list --query "[?policyType=='BuiltIn' && displayName=='$1'].name | [0]" -o tsv; }
  INHERIT="$(def 'Inherit a tag from the resource group if missing')"
  REQUIRE="$(def 'Require a tag on resources')"
  echo "  built-ins: inherit=$INHERIT require=$REQUIRE"

  for tag in project environment; do
    name="inherit-${tag}-tag"
    if ! az policy assignment show -n "$name" --scope "$RG_ID" -o none 2>/dev/null; then
      az policy assignment create -n "$name" --display-name "EventFlow: inherit '$tag' tag from resource group" \
        --policy "$INHERIT" --scope "$RG_ID" --params "{\"tagName\":{\"value\":\"$tag\"}}" \
        --mi-system-assigned --location "$LOC" --role Contributor --identity-scope "$RG_ID" -o none
    fi
    echo "  assignment ok: $name (Modify)"
  done
  if ! az policy assignment show -n require-owner-tag --scope "$RG_ID" -o none 2>/dev/null; then
    az policy assignment create -n require-owner-tag --display-name "EventFlow: require 'owner' tag (Deny)" \
      --policy "$REQUIRE" --scope "$RG_ID" --params '{"tagName":{"value":"owner"}}' -o none
  fi
  echo "  assignment ok: require-owner-tag (Deny)"

  say "Trigger a compliance scan, then remediate the untagged resources"
  az policy state trigger-scan -g "$RG" --no-wait
  for tag in project environment; do
    az policy remediation create -n "remediate-${tag}-$(date +%s)" -g "$RG" \
      --policy-assignment "$(az policy assignment show -n "inherit-${tag}-tag" --scope "$RG_ID" --query id -o tsv)" \
      --resource-discovery-mode ReEvaluateCompliance -o none && echo "  remediation started: $tag"
  done
  echo "  Compliance results appear in 5-30 min: Portal > Policy > Compliance (scope $RG)."
  echo "  To remove after the demo: az policy assignment delete -n require-owner-tag --scope $RG_ID"
}

show() {
  say "Values (none of these are secrets)"
  RT_CID="$(runtime_identity clientId)"
  GH_CID="$(az identity show -n id-eventflow-github -g "$RG" --query clientId -o tsv 2>/dev/null || true)"
  echo "Storage account ........ $ST"
  echo "Key Vault ............... $KV  (https://${KV}.vault.azure.net/)"
  echo "Function App ............ $FUNC"
  echo "Runtime identity client . $RT_CID"
  echo
  echo "GitHub repository SECRETS (Settings > Secrets and variables > Actions):"
  echo "  AZURE_CLIENT_ID=$GH_CID"
  echo "  AZURE_TENANT_ID=$TENANT_ID"
  echo "  AZURE_SUBSCRIPTION_ID=$SUB_ID"
  echo "GitHub repository VARIABLES: DOCKERHUB_REPO=zuhairamirali7/eventflow AZURE_RG=$RG AZURE_APP_NAME=$APP"
  echo
  echo "Container App env vars for v0.4.0 (set by 'demo-v040.sh app-config'):"
  echo "  AZURE_CLIENT_ID=$RT_CID KEY_VAULT_URL=https://${KV}.vault.azure.net/"
  echo "  TICKET_QUEUE_URL=https://${ST}.queue.core.windows.net/${QUEUE}"
  echo "  TICKET_BLOB_CONTAINER_URL=https://${ST}.blob.core.windows.net/${CONTAINER}"
}

case "$STAGE" in
  infra) infra ;;
  policy) policy ;;
  show) show ;;
  *) echo "usage: $0 infra|policy|show" >&2; exit 2 ;;
esac
