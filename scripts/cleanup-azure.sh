#!/usr/bin/env bash
# Delete the whole EventFlow resource group (environment, app, Log Analytics, alerts, optional Postgres).
# Capture evidence FIRST: scripts/evidence-capture.sh. Deletion cannot be undone.
set -euo pipefail

RG="${RG:-rg-eventflow}"
az account show -o none || { echo "Run az login first" >&2; exit 1; }

echo "REMINDER: have you captured evidence (scripts/evidence-capture.sh, screenshots, KQL results)?"
echo "Resources in $RG:"
az resource list -g "$RG" --query "[].{name:name,type:type}" -o table
echo
read -r -p "Type the resource group name ($RG) to permanently delete it: " typed
if [ "$typed" != "$RG" ]; then
  echo "Name did not match. Aborted."
  exit 1
fi
az group delete -n "$RG" --yes --no-wait
echo "Deletion started (runs in the background). Check: az group exists -n $RG"
