from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response

from . import keyvault, telemetry
from .cache import TTLCache
from .config import Settings, get_settings
from .db import make_engine, make_sessionmaker
from .errors import install_error_handlers
from .logging import setup_logging
from .metrics import Metrics
from .middleware import ObservabilityMiddleware
from .routers import admin, auth, bookings, chaos, events, files, health, organizer, system, tickets

log = logging.getLogger("eventflow")

_NO_SPA_PREFIXES = ("/api", "/health", "/docs")
_IMMUTABLE = "public, max-age=31536000, immutable"
_SHORT = "public, max-age=3600"


def _make_spa_handler(static_dir: str):
    root = Path(static_dir).resolve()
    if not root.is_dir():
        return None

    def handler(request: Request) -> Response | None:
        path = request.url.path
        if request.method not in ("GET", "HEAD") or any(
            path == p or path.startswith(p + "/") for p in _NO_SPA_PREFIXES
        ):
            return None
        rel = path.lstrip("/")
        if rel:
            candidate = (root / rel).resolve()
            if candidate.is_file() and candidate.is_relative_to(root):
                cache = _IMMUTABLE if path.startswith("/assets/") else _SHORT
                if candidate.name == "index.html":
                    cache = "no-cache"
                return FileResponse(candidate, headers={"Cache-Control": cache})
        if path.startswith("/assets/"):
            return None  # a missing hashed asset must 404, not return HTML
        index = root / "index.html"
        if index.is_file():
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
        return None

    return handler


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level)
    engine = make_engine(
        settings.database_url, pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow, pool_timeout=settings.db_pool_timeout,
    )  # fmt: skip
    telemetry.instrument_engine(engine)
    metrics = Metrics()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.run_migrations_on_start and settings.app_env in ("local", "test"):
            from .migrate import upgrade_head

            upgrade_head()
            log.info("migrations applied on start")
        elif settings.run_migrations_on_start:
            log.warning("RUN_MIGRATIONS_ON_START ignored outside local/test; run `python -m app.migrate` as a separate step")
        if settings.seed_on_start:
            if settings.app_env == "production" or not settings.seed_demo_password:
                log.warning("SEED_ON_START ignored (production or SEED_DEMO_PASSWORD missing)")
            else:
                from .seed import run_seed

                run_seed(app.state.sessionmaker, settings.seed_demo_password, reset=False)
        log.info(
            "eventflow starting",
            extra={"version": settings.app_version, "revision": settings.container_app_revision, "replica": settings.container_app_replica_name},
        )
        log.info(
            "startup config secrets_source=%s telemetry=%s tickets=%s chaos=%s event_cache_s=%s pool=%s+%s",
            keyvault.state["source"], telemetry.state["enabled"], settings.tickets_enabled, settings.chaos_active,
            settings.event_list_cache_seconds, settings.db_pool_size, settings.db_max_overflow,
        )
        yield
        engine.dispose()

    app = FastAPI(
        title="EventFlow API",
        version=settings.app_version,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = make_sessionmaker(engine)
    app.state.metrics = metrics
    app.state.event_list_cache = TTLCache(settings.event_list_cache_seconds)
    app.state.chaos_until = 0.0
    app.state.started_at = datetime.now(UTC)
    app.state.started_mono = time.monotonic()

    install_error_handlers(app, _make_spa_handler(settings.static_dir))

    for r in (health, system, auth, events, bookings, tickets, files, chaos, organizer, admin):
        app.include_router(r.router)

    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware, allow_origins=settings.cors_origin_list, allow_methods=["*"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"], expose_headers=["X-Request-ID"],
        )  # fmt: skip
    app.add_middleware(
        ObservabilityMiddleware, metrics=metrics, hsts=settings.app_env != "local", upload_container_url=settings.upload_container_url,
        revision=settings.container_app_revision, replica=settings.container_app_replica_name,
    )  # fmt: skip
    return app


def _default_app() -> FastAPI:
    # Order matters: secrets from Key Vault must be in the environment before Settings are built,
    # and OpenTelemetry must be configured before FastAPI/SQLAlchemy objects are created.
    keyvault.load_secrets_into_env()
    get_settings.cache_clear()
    telemetry.configure()
    return create_app()


app = _default_app()
