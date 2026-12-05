#!/usr/bin/env bash
# EventFlow v0.4.0 demo helpers for Cloud Shell. Run provision-v040.sh infra first.
#
#   bash demo-v040.sh function func.zip   # deploy the ticket worker (remote build)
#   bash demo-v040.sh app-config          # point ca-eventflow at Key Vault / queue / blob / App Insights
#   bash demo-v040.sh status              # probes, env (names only), replicas, identity
#   bash demo-v040.sh logcap 0.3|0.1      # raise the main workspace cap for the load test, then revert
#   bash demo-v040.sh chaos [seconds]     # self-healing: liveness fails, Azure restarts the container
#   bash demo-v040.sh drop-ca-secrets     # ONLY after secrets_source=keyvault is verified
set -euo pipefail
CMD="${1:-status}"
RG="${RG:-rg-eventflow}"; APP="${APP:-ca-eventflow}"
SUB_ID="$(az account show --query id -o tsv)"; SFX="$(printf '%s' "$SUB_ID" | md5sum | cut -c1-6)"
ST="${ST:-stevflow${SFX}}"; KV="${KV:-kv-eventflow-${SFX}}"; FUNC="${FUNC:-func-eventflow-tix-${SFX}}"
FQDN="$(az containerapp show -n "$APP" -g "$RG" --query properties.configuration.ingress.fqdn -o tsv)"

case "$CMD" in
  function)
    zip="${2:?usage: demo-v040.sh function func.zip}"
    az functionapp deployment source config-zip -g "$RG" -n "$FUNC" --src "$zip" --build-remote true -o none
    az functionapp function list -g "$RG" -n "$FUNC" --query "[].name" -o tsv ;;
  app-config)
    RT_CID="$(az identity list --query "[?name=='id-eventflow-runtime'] | [0].clientId" -o tsv)"
    # Task 14 scale/resources are untouched: this only adds environment variables (new revision).
    az containerapp update -n "$APP" -g "$RG" -o none --set-env-vars \
      "AZURE_CLIENT_ID=$RT_CID" \
      "KEY_VAULT_URL=https://${KV}.vault.azure.net/" \
      "TICKET_QUEUE_URL=https://${ST}.queue.core.windows.net/ticket-requests" \
      "TICKET_BLOB_CONTAINER_URL=https://${ST}.blob.core.windows.net/tickets" \
      "EVENT_LIST_CACHE_SECONDS=5" "DB_POOL_SIZE=10" "DB_MAX_OVERFLOW=5" "DB_POOL_TIMEOUT=10" \
      "CHAOS_ENABLED=true" "OTEL_SAMPLING_RATIO=0.1"
    echo "configured; check the startup log for: secrets_source=keyvault telemetry=True tickets=True chaos=True" ;;
  status)
    az containerapp show -n "$APP" -g "$RG" --query "{image:properties.template.containers[0].image, minReplicas:properties.template.scale.minReplicas, maxReplicas:properties.template.scale.maxReplicas, latest:properties.latestRevisionName, identity:identity.type}" -o table
    echo "probes:"; az containerapp show -n "$APP" -g "$RG" --query "properties.template.containers[0].probes[].{type:type, path:httpGet.path, period:periodSeconds, failures:failureThreshold}" -o table
    echo "env (names only):"; az containerapp show -n "$APP" -g "$RG" --query "properties.template.containers[0].env[].name" -o tsv | tr '\n' ' '; echo
    echo "app: https://$FQDN" ;;
  logcap)
    gb="${2:?usage: demo-v040.sh logcap 0.3}"
    law="$(az monitor log-analytics workspace list -g "$RG" --query "[?name!='log-eventflow-apm'] | [0].name" -o tsv)"
    az monitor log-analytics workspace update -g "$RG" -n "$law" --quota "$gb" -o none
    echo "$law daily cap = $gb GB" ;;
  chaos)
    secs="${2:-60}"
    tok="$(az keyvault secret show --vault-name "$KV" -n chaos-token --query value -o tsv)"
    curl -sS -X POST "https://$FQDN/api/chaos/liveness-failure?seconds=$secs" -H "X-Chaos-Token: $tok"; echo
    unset tok
    for i in $(seq 1 24); do
      code="$(curl -s -o /dev/null -w '%{http_code}' "https://$FQDN/health/live")"
      restarts="$(az containerapp replica list -n "$APP" -g "$RG" --query "[0].properties.containers[0].restartCount" -o tsv 2>/dev/null || echo '?')"
      printf '%s  /health/live=%s  restartCount=%s\n' "$(date +%T)" "$code" "$restarts"
      sleep 5
    done ;;
  drop-ca-secrets)
    for pair in DATABASE_URL JWT_SECRET; do
      ref="$(az containerapp show -n "$APP" -g "$RG" --query "properties.template.containers[0].env[?name=='$pair'].secretRef | [0]" -o tsv)"
      [ -n "$ref" ] || continue
      az containerapp update -n "$APP" -g "$RG" --remove-env-vars "$pair" -o none
      az containerapp secret remove -n "$APP" -g "$RG" --secret-names "$ref" -o none
      echo "removed env $pair and Container App secret $ref (now read from Key Vault)"
    done ;;
  *) echo "unknown command $CMD" >&2; exit 2 ;;
esac
