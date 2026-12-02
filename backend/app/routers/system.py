from __future__ import annotations

import time
from datetime import UTC, datetime

from fastapi import APIRouter, Request

from ..config import Settings

router = APIRouter(prefix="/api/system", tags=["system"])


def system_info(settings: Settings, started_at: datetime, started_mono: float) -> dict:
    return {
        "app": "eventflow",
        "version": settings.app_version,
        "revision": settings.container_app_revision,
        "replica": settings.container_app_replica_name,
        "started_at": started_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "uptime_seconds": round(time.monotonic() - started_mono, 1),
        "environment": settings.app_env,
    }


@router.get("/info")
def info(request: Request):
    s = request.app.state
    return system_info(s.settings, s.started_at, s.started_mono)
