#!/usr/bin/env bash
# Revision / traffic-splitting helper for the canary and rollback exercise.
# Status: implementation-ready, not yet executed. Verify every flag against `az containerapp --help`
# (the containerapp extension changes between releases).
#
# Env: RG (rg-eventflow), APP (ca-eventflow)
set -euo pipefail

RG="${RG:-rg-eventflow}"
APP="${APP:-ca-eventflow}"

usage() {
  cat <<USAGE
usage: $0 <command> [args]
  multi                              switch the app to multiple-revision mode
  status                             list revisions with traffic weights and replica counts
  deploy-v2 <image> <suffix>         create a new revision at 0% traffic (stable keeps 100%)
  split <stable> <canary> <pct>      send <pct>% to canary, rest to stable (revision names)
  promote <rev>                      send 100% to <rev>
  rollback <stable>                  send 100% back to <stable> (no rebuild needed)
  observe <url> [n]                  call /api/system/info n times (default 50), tally revisions
  deactivate <rev>                   deactivate an unused revision (stops its cost)
  labels <stable> <canary>           add labels 'stable' and 'canary' (revision-specific URLs)
USAGE
  exit 2
}

cmd="${1:-}"
[ -n "$cmd" ] || usage
shift || true

case "$cmd" in
  multi)
    az containerapp revision set-mode -n "$APP" -g "$RG" --mode multiple -o table
    ;;
  status)
    az containerapp revision list -n "$APP" -g "$RG" \
      --query "[].{name:name,active:properties.active,traffic:properties.trafficWeight,replicas:properties.replicas,created:properties.createdTime,health:properties.healthState}" -o table
    ;;
  deploy-v2)
    image="${1:?image required}"; suffix="${2:?suffix required}"
    # Pin 100% to the currently serving revision first so the new one cannot take traffic when created.
    stable="$(az containerapp revision list -n "$APP" -g "$RG" \
      --query "sort_by([?properties.trafficWeight>\`0\`], &properties.trafficWeight)[-1].name" -o tsv)"
    [ -n "$stable" ] || stable="$(az containerapp show -n "$APP" -g "$RG" --query properties.latestReadyRevisionName -o tsv)"
    echo "Stable revision: $stable"
    az containerapp ingress traffic set -n "$APP" -g "$RG" --revision-weight "$stable=100" -o none
    az containerapp update -n "$APP" -g "$RG" --image "$image" --revision-suffix "$suffix" -o none
    new="$(az containerapp revision list -n "$APP" -g "$RG" --query "[?ends_with(name, '--$suffix')].name | [0]" -o tsv)"
    echo "New revision: $new"
    az containerapp ingress traffic set -n "$APP" -g "$RG" --revision-weight "$stable=100" "$new=0" -o none
    echo "Done. v2 receives 0% traffic. Test it directly via a label URL (see 'labels') then run: $0 split $stable $new 20"
    ;;
  split)
    stable="${1:?stable revision}"; canary="${2:?canary revision}"; pct="${3:?percent}"
    if ! [[ "$pct" =~ ^[0-9]+$ ]] || [ "$pct" -gt 100 ]; then echo "pct must be 0..100" >&2; exit 2; fi
    az containerapp ingress traffic set -n "$APP" -g "$RG" \
      --revision-weight "$stable=$((100 - pct))" "$canary=$pct" -o table
    ;;
  promote)
    rev="${1:?revision}"
    az containerapp ingress traffic set -n "$APP" -g "$RG" --revision-weight "$rev=100" -o table
    ;;
  rollback)
    stable="${1:?stable revision}"
    az containerapp revision activate -n "$APP" -g "$RG" --revision "$stable" -o none 2>/dev/null || true
    az containerapp ingress traffic set -n "$APP" -g "$RG" --revision-weight "$stable=100" -o table
    ;;
  observe)
    url="${1:?base url}"; n="${2:-50}"
    URL="${url%/}" N="$n" python3 - <<'PY'
import collections, json, os, urllib.request, time
url, n = os.environ["URL"], int(os.environ["N"])
tally, replicas, errors = collections.Counter(), collections.Counter(), 0
for _ in range(n):
    try:
        with urllib.request.urlopen(url + "/api/system/info", timeout=30) as r:
            d = json.load(r)
        tally[f'{d.get("revision")} (version {d.get("version")})'] += 1
        replicas[d.get("replica")] += 1
    except Exception as e:  # noqa: BLE001
        errors += 1
    time.sleep(0.1)
print(f"{n} requests, {errors} errors")
for k, v in tally.most_common():
    print(f"  {v:4d}  {100*v/max(n-errors,1):5.1f}%  {k}")
print("replicas:", dict(replicas))
PY
    ;;
  deactivate)
    rev="${1:?revision}"
    az containerapp revision deactivate -n "$APP" -g "$RG" --revision "$rev" -o none
    ;;
  labels)
    stable="${1:?stable revision}"; canary="${2:?canary revision}"
    az containerapp revision label add -n "$APP" -g "$RG" --label stable --revision "$stable" -o none
    az containerapp revision label add -n "$APP" -g "$RG" --label canary --revision "$canary" -o none
    fqdn="$(az containerapp show -n "$APP" -g "$RG" --query properties.configuration.ingress.fqdn -o tsv)"
    echo "Label URLs follow https://${APP}---<label>.<environment-domain>; main FQDN is $fqdn"
    echo "Check exact URLs: az containerapp revision list -n $APP -g $RG --query \"[].{n:name,fqdn:properties.fqdn}\" -o table"
    ;;
  *) usage ;;
esac
