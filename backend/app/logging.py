from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime

_EXTRA = ("request_id", "method", "route", "status", "duration_ms", "revision", "replica", "version")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "ts": datetime.fromtimestamp(record.created, UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "msg": record.getMessage(),
        }
        for k in _EXTRA:
            if hasattr(record, k):
                data[k] = getattr(record, k)
        sec = getattr(record, "sec", None)
        if isinstance(sec, dict):  # structured security event (app/security_events.py)
            for k, v in sec.items():
                data.setdefault(k, v)
        if record.exc_info and record.exc_info[0] is not None:
            # Only the exception type and location: no message/args (may contain user data) and no locals.
            tb = record.exc_info[2]
            frames = []
            while tb is not None:
                frames.append(f"{tb.tb_frame.f_code.co_filename.split('/')[-1]}:{tb.tb_lineno}")
                tb = tb.tb_next
            data["exc_type"] = record.exc_info[0].__name__
            data["exc_where"] = frames[-3:]
        return json.dumps(data, separators=(",", ":"))


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger("eventflow")
    root.handlers = [handler]
    root.setLevel(level.upper())
    root.propagate = False
    for name in ("uvicorn", "uvicorn.error"):
        lg = logging.getLogger(name)
        lg.handlers = [handler]
        lg.propagate = False
    logging.getLogger("uvicorn.access").disabled = True
