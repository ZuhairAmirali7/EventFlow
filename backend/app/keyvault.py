"""Load secrets from Azure Key Vault at startup through the managed identity.

Express Container Apps environments have no Key Vault references, so the app reads the vault itself
before Settings are built. Off unless KEY_VAULT_URL is set. Secret values are never logged.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from . import azure_identity

log = logging.getLogger("eventflow")

# environment variable -> Key Vault secret name (vault names allow only letters, digits and dashes)
SECRET_MAP: dict[str, str] = {
    "DATABASE_URL": "database-url",
    "JWT_SECRET": "jwt-secret",
    "CHAOS_TOKEN": "chaos-token",
    "APPLICATIONINSIGHTS_CONNECTION_STRING": "appinsights-connection-string",
}
REQUIRED = {"DATABASE_URL", "JWT_SECRET"}
API_VERSION = "7.4"

state: dict[str, Any] = {"source": "env", "loaded": [], "missing": []}


def _get_secret(client: Any, vault_url: str, name: str, token: str) -> str | None:
    r = client.get(
        f"{vault_url.rstrip('/')}/secrets/{name}",
        params={"api-version": API_VERSION},
        headers={"Authorization": f"Bearer {token}"},
    )
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()["value"]


def load_secrets_into_env(environ: dict[str, str] | None = None) -> dict[str, Any]:
    """Fetch the mapped secrets and export them as environment variables.

    Key Vault wins over a value already in the environment (that is the point of the move). If the vault
    cannot be read, an existing environment value is kept so the app still starts; a *required* secret
    that is in neither place raises, because the app could not run correctly without it.
    """
    env = os.environ if environ is None else environ
    vault_url = env.get("KEY_VAULT_URL", "").strip()
    if not vault_url:
        state.update(source="env", loaded=[], missing=[])
        return dict(state)
    loaded: list[str] = []
    missing: list[str] = []
    error: str | None = None
    try:
        with azure_identity.http_client() as client:
            token = azure_identity.get_token("https://vault.azure.net", client)
            for var, name in SECRET_MAP.items():
                value = _get_secret(client, vault_url, name, token)
                if value:
                    env[var] = value
                    loaded.append(var)
                else:
                    missing.append(var)
    except Exception as exc:  # never include the message: it can carry URLs or tokens
        error = type(exc).__name__
        missing = [v for v in SECRET_MAP if v not in loaded]
    absent_required = [v for v in REQUIRED if v not in loaded and not env.get(v)]
    if absent_required:
        raise RuntimeError(f"Key Vault: required secrets unavailable: {', '.join(sorted(absent_required))} ({error or 'not found'})")
    if error:
        source = "env-fallback"
    elif REQUIRED <= set(loaded):
        source = "keyvault"
    else:
        source = "keyvault-partial"
    state.update(source=source, loaded=loaded, missing=missing, error=error)
    return dict(state)
