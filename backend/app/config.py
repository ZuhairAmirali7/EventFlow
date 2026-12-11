from __future__ import annotations

import socket
from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "dev-insecure-secret-change-me-0123456789"  # noqa: S105 - local only


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    database_url: str = "postgresql+psycopg://eventflow:eventflow@localhost:5432/eventflow"
    jwt_secret: str = DEFAULT_JWT_SECRET
    app_env: str = Field(default="local", pattern="^(local|test|demo|production)$")
    app_version: str = "0.1.0"
    container_app_revision: str = "local"
    container_app_replica_name: str = Field(default_factory=socket.gethostname)
    static_dir: str = "/app/static"
    run_migrations_on_start: bool = False
    seed_on_start: bool = False
    seed_demo_password: str | None = None
    log_level: str = "INFO"
    cors_origins: str = ""
    azure_metrics_resource_id: str | None = None
    jwt_ttl_seconds: int = 3600
    # Number of trusted reverse proxies that append to X-Forwarded-For (Azure Container Apps
    # ingress = 1). 0 = ignore forwarding headers (local/test). See app/client_ip.py.
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)

    # ---- v0.4.0 (every feature is off when its variable is absent) ----
    # DB pool: v0.3.0 used 5 + 2 overflow with a 5 s timeout, which ran out under load (Nov 29: 46 x 503).
    db_pool_size: int = Field(default=10, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    db_pool_timeout: float = Field(default=10.0, gt=0, le=60)
    # Short TTL cache for the anonymous public event list (0 = off).
    event_list_cache_seconds: float = Field(default=0.0, ge=0, le=300)
    # Self-healing demo: /health/live can be made to fail for N seconds via a token-protected endpoint.
    chaos_enabled: bool = False
    chaos_token: str | None = None
    # User-assigned managed identity client id (Container Apps exposes only the endpoint).
    azure_client_id: str | None = None
    # Async tickets: Storage Queue producer + private Blob container read through the managed identity.
    ticket_queue_url: str | None = None
    ticket_blob_container_url: str | None = None
    ticket_link_ttl_seconds: int = Field(default=900, ge=30, le=86400)
    # v0.5.0 user uploads: private "uploads" container; browsers get short-lived user-delegation SAS URLs.
    upload_container_url: str | None = None
    upload_sas_ttl_seconds: int = Field(default=600, ge=60, le=3600)
    upload_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1, le=100 * 1024 * 1024)
    # Application Insights (OpenTelemetry). Connection string usually comes from Key Vault.
    applicationinsights_connection_string: str | None = None
    otel_sampling_ratio: float = Field(default=0.1, ge=0.0, le=1.0)

    @property
    def tickets_enabled(self) -> bool:
        return bool(self.ticket_queue_url and self.ticket_blob_container_url)

    @property
    def uploads_enabled(self) -> bool:
        return bool(self.upload_container_url)

    @property
    def chaos_active(self) -> bool:
        return self.chaos_enabled and bool(self.chaos_token) and len(self.chaos_token or "") >= 16

    @field_validator("database_url")
    @classmethod
    def _normalise_url(cls, v: str) -> str:
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://") :]
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    @field_validator("container_app_replica_name", mode="before")
    @classmethod
    def _replica_fallback(cls, v):
        return v or socket.gethostname()

    @model_validator(mode="after")
    def _check_secret(self) -> Settings:
        if self.app_env != "local" and (self.jwt_secret == DEFAULT_JWT_SECRET or len(self.jwt_secret) < 32):
            raise ValueError(
                "JWT_SECRET must be set to a random value of at least 32 characters when APP_ENV is not 'local'"
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
