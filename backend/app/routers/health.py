from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .chaos import liveness_failing

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live(request: Request):
    left = liveness_failing(request.app.state)
    if left > 0:
        return JSONResponse({"status": "failing", "reason": "chaos", "seconds_left": round(left)}, status_code=503)
    return {"status": "ok"}


@router.get("/ready")
def ready(request: Request):
    try:
        with request.app.state.engine.connect() as conn:
            conn.execute(text("SET LOCAL statement_timeout = 2000"))
            conn.execute(text("SELECT 1"))
        return {"status": "ready", "checks": {"database": "ok"}}
    except Exception:
        return JSONResponse({"status": "not_ready", "checks": {"database": "error"}}, status_code=503)
