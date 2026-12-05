"""Application Insights through the Azure Monitor OpenTelemetry distro. Off unless
APPLICATIONINSIGHTS_CONNECTION_STRING is set (Express environments have no built-in OTel agent)."""

from __future__ import annotations

import logging
import os

log = logging.getLogger("eventflow")
state = {"enabled": False}


def configure(sampling_ratio: float | None = None) -> bool:
    conn = os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING")
    if not conn or state["enabled"]:
        return state["enabled"]
    try:
        from azure.monitor.opentelemetry import configure_azure_monitor
        from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
    except ImportError:
        log.warning("telemetry packages not installed; App Insights disabled")
        return False
    ratio = sampling_ratio if sampling_ratio is not None else float(os.environ.get("OTEL_SAMPLING_RATIO", "0.1"))
    os.environ.setdefault("OTEL_SERVICE_NAME", "eventflow-api")
    # FastAPI and httpx (queue/blob/Key Vault calls) are instrumented by the distro itself.
    # Logs are NOT exported: they already go to Log Analytics/Sentinel, and a logger name that
    # nothing writes to keeps App Insights ingestion (and cost) to traces and metrics only.
    configure_azure_monitor(
        connection_string=conn,
        sampling_ratio=ratio,
        enable_live_metrics=True,
        logger_name="eventflow.otel-unused",
    )
    # psycopg 3 driver spans -> the Postgres node on the Application Map. (The SQLAlchemy instrumentor
    # does not support SQLAlchemy 2.1 yet, so the driver level is used instead.)
    if not PsycopgInstrumentor().is_instrumented_by_opentelemetry:
        PsycopgInstrumentor().instrument(enable_commenter=False)
    state["enabled"] = True
    return True


def instrument_engine(engine) -> None:
    """Kept for call-site stability: database spans come from the psycopg driver (see configure)."""
    return None
