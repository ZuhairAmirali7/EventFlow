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
