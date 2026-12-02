"""Optional Azure Monitor metrics via the Container Apps managed identity (no Azure SDK needed)."""

from __future__ import annotations

import logging
import os
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any

log = logging.getLogger("eventflow")

NAMESPACE = "microsoft.app/containerapps"
METRIC_NAMES = ["Replicas", "UsageNanoCores", "WorkingSetBytes", "Requests"]
CACHE_TTL = 60.0
PORTAL_HINT = (
    "Azure Portal > Container App > Monitoring > Metrics (namespace microsoft.app/containerapps). "
    "Values shown here are aggregate Azure Monitor data; request/latency values elsewhere on this page are instance-local."
)

_cache: dict[str, Any] = {"at": 0.0, "key": None, "value": None}
_lock = threading.Lock()


def _http_client():  # indirection so tests can inject a mock transport
    import httpx

    return httpx.Client(timeout=5.0)


def _get_token(client) -> str:
    endpoint = os.environ["IDENTITY_ENDPOINT"]
    header = os.environ["IDENTITY_HEADER"]
    r = client.get(
        endpoint,
        params={"resource": "https://management.azure.com/", "api-version": "2019-08-01"},
        headers={"X-IDENTITY-HEADER": header},
    )
    r.raise_for_status()
    return r.json()["access_token"]


def _parse(payload: dict) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for m in payload.get("value", []):
        name = m.get("name", {}).get("value")
        latest = None
        for series in m.get("timeseries", []):
            for dp in series.get("data", []):
                if any(dp.get(k) is not None for k in ("average", "maximum", "total")):
                    latest = dp
        if latest is not None:
            out[name] = {
                "unit": m.get("unit"),
                "timestamp": latest.get("timeStamp"),
                "average": latest.get("average"),
                "maximum": latest.get("maximum"),
                "total": latest.get("total"),
            }
        else:
            out[name] = {"unit": m.get("unit"), "timestamp": None, "average": None, "maximum": None, "total": None}
    return out


def _fetch(resource_id: str) -> dict[str, Any]:
    if not (os.environ.get("IDENTITY_ENDPOINT") and os.environ.get("IDENTITY_HEADER")):
        return {"configured": False, "metrics": None, "error": "managed identity endpoint not available in this environment"}
    end = datetime.now(UTC)
    start = end - timedelta(minutes=15)
    with _http_client() as client:
        token = _get_token(client)
        r = client.get(
            f"https://management.azure.com{resource_id}/providers/microsoft.insights/metrics",
            params={
                "api-version": "2023-10-01",
                "metricnames": ",".join(METRIC_NAMES),
                "metricnamespace": NAMESPACE,
                "timespan": f"{start:%Y-%m-%dT%H:%M:%SZ}/{end:%Y-%m-%dT%H:%M:%SZ}",
                "interval": "PT1M",
                "aggregation": "Average,Maximum,Total",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        r.raise_for_status()
        return {
            "configured": True,
            "source": "azure-monitor (fetched via managed identity)",
            "fetched_at": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "scope": "aggregate across all replicas of the container app",
            "namespace": NAMESPACE,
            "metrics": _parse(r.json()),
        }


def get_azure_metrics(resource_id: str | None) -> dict[str, Any]:
    if not resource_id:
        return {"configured": False, "metrics": None, "portal_hint": PORTAL_HINT}
    with _lock:
        if _cache["key"] == resource_id and time.monotonic() - _cache["at"] < CACHE_TTL:
            return _cache["value"]
        try:
            value = _fetch(resource_id)
        except Exception as exc:  # graceful failure; never leak tokens/URLs
            log.warning("azure metrics fetch failed: %s", type(exc).__name__)
            value = {"configured": True, "metrics": None, "error": f"fetch failed ({type(exc).__name__})"}
        value["portal_hint"] = PORTAL_HINT
        _cache.update(at=time.monotonic(), key=resource_id, value=value)
        return value


def reset_cache() -> None:
    _cache.update(at=0.0, key=None, value=None)
