#!/usr/bin/env bash
# Capture sanitised Azure evidence into docs/evidence/azure/ (MASTER_PLAN section 2.2).
# Status: implementation-ready, not yet executed.
# Env: RG (rg-eventflow), APP (ca-eventflow), ENV_NAME (cae-eventflow), OUT (docs/evidence/azure)
# Secret values (configuration.secrets[].value) are removed with jq; connection strings in env values are masked.
set -euo pipefail

RG="${RG:-rg-eventflow}"
APP="${APP:-ca-eventflow}"
ENV_NAME="${ENV_NAME:-cae-eventflow}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="${OUT:-$HERE/../docs/evidence/azure}"
command -v jq >/dev/null || { echo "jq is required" >&2; exit 1; }
az account show -o none || { echo "Run az login first" >&2; exit 1; }
mkdir -p "$OUT"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"

# Remove secret values and any env value that looks like a credential-bearing URL.
SANITISE='
  (if .properties.configuration.secrets then .properties.configuration.secrets |= map(del(.value)) else . end)
  | (.properties.template.containers[]?.env[]? |= (if (.value // "" | test("://[^/]*:[^/]*@")) then .value = "REDACTED" else . end))
  | del(.properties.customDomainVerificationId)
'

save() { # save <file> <command...>
  local f="$OUT/$1-$stamp"; shift
  echo "capturing $f"
  "$@" > "$f.tmp"
  mv "$f.tmp" "$f"
}

az containerapp show -n "$APP" -g "$RG" -o json | jq "$SANITISE" > "$OUT/containerapp-show-$stamp.json"
echo "wrote containerapp-show-$stamp.json"

az containerapp show -n "$APP" -g "$RG" \
  --query "{cpu:properties.template.containers[0].resources.cpu,memory:properties.template.containers[0].resources.memory,minReplicas:properties.template.scale.minReplicas,maxReplicas:properties.template.scale.maxReplicas,rules:properties.template.scale.rules,probes:properties.template.containers[0].probes,image:properties.template.containers[0].image,fqdn:properties.configuration.ingress.fqdn,mode:properties.configuration.activeRevisionsMode}" \
  -o json > "$OUT/revision-settings-$stamp.json"
echo "wrote revision-settings-$stamp.json"

az containerapp env show -n "$ENV_NAME" -g "$RG" -o json \
  | jq 'del(.properties.appLogsConfiguration.logAnalyticsConfiguration.sharedKey)' > "$OUT/environment-show-$stamp.json"
echo "wrote environment-show-$stamp.json"

save revision-list az containerapp revision list -n "$APP" -g "$RG" -o table
save replica-list az containerapp replica list -n "$APP" -g "$RG" -o table || true
save logs-console az containerapp logs show -n "$APP" -g "$RG" --type console --tail 100 --format text
save logs-system az containerapp logs show -n "$APP" -g "$RG" --type system --tail 100 --format text
az group show -n "$RG" -o json > "$OUT/resource-group-$stamp.json"

echo
echo "Done: $OUT"
echo "Review the files for personal data (IPs, emails, tokens) before committing. Never commit docs/evidence/raw/."
