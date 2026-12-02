from __future__ import annotations

import os

import psutil
from fastapi import APIRouter, Request
from sqlalchemy import text

from .. import security_events as sev
from ..deps import Admin
from ..services.azure_metrics import get_azure_metrics
from .system import system_info

router = APIRouter(prefix="/api/admin", tags=["admin"])

_proc = psutil.Process(os.getpid())
_proc.cpu_percent(None)  # prime


@router.get("/operations")
def operations(request: Request, admin: Admin):
    sev.emit(
        request,
        "admin.operations.view",
        outcome="success",
        severity="info",
        status=200,
        user_id=admin.id,
        user_role=admin.role,
    )
    st = request.app.state
    pool = st.engine.pool
    db_status = "ok"
    try:
        with st.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"
    with _proc.oneshot():
        process = {
            "rss_bytes": _proc.memory_info().rss,
            "cpu_percent": _proc.cpu_percent(None),
            "threads": _proc.num_threads(),
        }
    return {
        "system": system_info(st.settings, st.started_at, st.started_mono),
        "process": process,
        "requests": st.metrics.snapshot(),
        "database": {
            "status": db_status,
            "pool_size": pool.size(),
            "checked_out": pool.checkedout(),
            "overflow": max(0, pool.overflow()),
        },
        "azure": get_azure_metrics(st.settings.azure_metrics_resource_id),
    }
