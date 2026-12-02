#!/usr/bin/env bash
# Smoke test a running EventFlow instance.
#   scripts/smoke.sh https://<fqdn> [--retries N]
# Optional env: EXPECT_VERSION (assert /api/system/info version), EXPECT_REVISION (substring of revision).
# Exits non-zero if any check fails. Prints per-request timings.
set -euo pipefail

BASE_URL="${1:-}"
RETRIES=1
if [ "${2:-}" = "--retries" ]; then RETRIES="${3:-1}"; fi
if [ -z "$BASE_URL" ]; then
  echo "usage: $0 <base-url> [--retries N]" >&2
  exit 2
fi
BASE_URL="${BASE_URL%/}"
fail=0
body="$(mktemp)"
trap 'rm -f "$body"' EXIT

# check <path> <expected-status> -> sets LAST_BODY file contents in $body
check() {
  local path="$1" want="$2" out code t attempt
  for attempt in $(seq 1 "$RETRIES"); do
    out="$(curl -sS -o "$body" -w '%{http_code} %{time_total}' --max-time 60 "$BASE_URL$path" 2>&1 || true)"
    code="${out%% *}"
    t="${out##* }"
    if [ "$code" = "$want" ]; then
      printf 'PASS %-22s status=%s time=%ss\n' "$path" "$code" "$t"
      return 0
    fi
    if [ "$attempt" -lt "$RETRIES" ]; then sleep 5; fi
  done
  printf 'FAIL %-22s status=%s (wanted %s) detail=%s\n' "$path" "$code" "$want" "$(head -c 200 "$body" 2>/dev/null)"
  fail=1
  return 0
}

echo "Smoke test against $BASE_URL (first request may include a scale-from-zero cold start)"
check /health/live 200
check /health/ready 200
check /api/system/info 200
if [ -s "$body" ] && python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$body" 2>/dev/null; then
  info="$(cat "$body")"
  version="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("version",""))' "$info")"
  revision="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("revision",""))' "$info")"
  echo "     reported version=$version revision=$revision"
  if [ -n "${EXPECT_VERSION:-}" ] && [ "$version" != "$EXPECT_VERSION" ]; then
    echo "FAIL version mismatch: expected '$EXPECT_VERSION' got '$version'"
    fail=1
  fi
  if [ -n "${EXPECT_REVISION:-}" ] && [[ "$revision" != *"$EXPECT_REVISION"* ]]; then
    echo "FAIL revision mismatch: expected substring '$EXPECT_REVISION' got '$revision'"
    fail=1
  fi
fi
check "/api/events?page_size=1" 200
if [ -s "$body" ] && ! python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert "items" in d' "$body" 2>/dev/null; then
  echo "FAIL /api/events did not return a paginated object"
  fail=1
fi

if [ "$fail" -ne 0 ]; then
  echo "SMOKE TEST FAILED"
  exit 1
fi
echo "SMOKE TEST PASSED"
