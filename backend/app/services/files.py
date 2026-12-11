"""User uploads: a private Blob container reached through the managed identity.

The app never proxies file bytes. It asks Storage for a *user delegation key* (needs the
"Storage Blob Delegator" role on the account) and signs short-lived SAS URLs with it, so the browser
talks to Blob Storage directly. No account keys exist anywhere. Storage REST is used over httpx
(the image has no Azure SDK).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import threading
import time
import uuid
import xml.etree.ElementTree as ET  # noqa: S405 - parses responses from Azure Storage only
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote, urlsplit

from .. import azure_identity
from ..config import Settings

STORAGE_RESOURCE = "https://storage.azure.com/"
SAS_VERSION = "2022-11-02"
API_VERSION = "2023-11-03"
_FILENAME_BAD = re.compile(r"[^A-Za-z0-9._ -]+")

_key_lock = threading.Lock()
_key_cache: dict[str, Any] = {}


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def split_container_url(settings: Settings) -> tuple[str, str, str]:
    """-> (account_url, account_name, container)."""
    u = urlsplit((settings.upload_container_url or "").rstrip("/"))
    return f"{u.scheme}://{u.netloc}", u.netloc.split(".")[0], u.path.strip("/")


def user_prefix(user_id: int) -> str:
    return f"u{user_id}/"


def safe_filename(name: str) -> str:
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    base = _FILENAME_BAD.sub("_", base).strip(" .") or "file"
    return base[:100]


def new_blob_name(user_id: int, filename: str) -> str:
    return f"{user_prefix(user_id)}{uuid.uuid4().hex[:8]}-{safe_filename(filename)}"


def display_name(blob: str) -> str:
    return blob.split("/", 1)[-1].split("-", 1)[-1]


def owns(user_id: int, blob: str) -> bool:
    return blob.startswith(user_prefix(user_id)) and ".." not in blob and len(blob) > len(user_prefix(user_id))


def _text(el: ET.Element, tag: str) -> str:
    found = el.find(tag)
    return (found.text or "") if found is not None else ""


def get_delegation_key(settings: Settings, client: Any) -> dict[str, str]:
    """User delegation key, cached until 10 minutes before it expires."""
    account_url = split_container_url(settings)[0]
    with _key_lock:
        cached = _key_cache.get(account_url)
        if cached and cached["_exp"] - 600 > time.time():
            return cached
    now = datetime.now(UTC)
    expiry = now + timedelta(hours=1)
    body = f"<KeyInfo><Start>{_iso(now)}</Start><Expiry>{_iso(expiry)}</Expiry></KeyInfo>"
    token = azure_identity.get_token(STORAGE_RESOURCE, client)
    r = client.post(
        f"{account_url}/?restype=service&comp=userdelegationkey",
        content=body.encode(),
        headers={"Authorization": f"Bearer {token}", "x-ms-version": API_VERSION, "Content-Type": "application/xml"},
    )
    r.raise_for_status()
    root = ET.fromstring(r.text.lstrip("﻿"))  # noqa: S314
    key = {t: _text(root, t) for t in (
        "SignedOid", "SignedTid", "SignedStart", "SignedExpiry", "SignedService", "SignedVersion", "Value")}  # fmt: skip
    key["_exp"] = expiry.timestamp()  # type: ignore[assignment]
    with _key_lock:
        _key_cache[account_url] = key
    return key


def clear_key_cache() -> None:
    with _key_lock:
        _key_cache.clear()


def sign_blob_sas(account: str, container: str, blob: str, key: dict[str, str], perms: str, start: datetime, expiry: datetime) -> str:
    """Blob-level user delegation SAS query string (signed resource ``b``)."""
    canonical = f"/blob/{account}/{container}/{blob}"
    fields = [
        perms, _iso(start), _iso(expiry), canonical,
        key["SignedOid"], key["SignedTid"], key["SignedStart"], key["SignedExpiry"], key["SignedService"], key["SignedVersion"],
        "", "", "",  # authorized / unauthorized user object id, correlation id
        "", "https", SAS_VERSION, "b", "", "",  # ip, protocol, version, resource, snapshot, encryption scope
        "", "", "", "", "",  # rscc rscd rsce rscl rsct
    ]  # fmt: skip
    sig = base64.b64encode(hmac.new(base64.b64decode(key["Value"]), "\n".join(fields).encode(), hashlib.sha256).digest()).decode()
    q = {
        "sp": perms, "st": _iso(start), "se": _iso(expiry), "skoid": key["SignedOid"], "sktid": key["SignedTid"],
        "skt": key["SignedStart"], "ske": key["SignedExpiry"], "sks": key["SignedService"], "skv": key["SignedVersion"],
        "spr": "https", "sv": SAS_VERSION, "sr": "b", "sig": sig,
    }  # fmt: skip
    return "&".join(f"{k}={quote(v, safe='')}" for k, v in q.items())


def sas_url(settings: Settings, blob: str, perms: str, client: Any) -> tuple[str, int]:
    account_url, account, container = split_container_url(settings)
    key = get_delegation_key(settings, client)
    start = datetime.now(UTC) - timedelta(minutes=2)  # tolerate clock skew
    ttl = settings.upload_sas_ttl_seconds
    expiry = datetime.now(UTC) + timedelta(seconds=ttl)
    qs = sign_blob_sas(account, container, blob, key, perms, start, expiry)
    return f"{account_url}/{container}/{quote(blob, safe='/')}?{qs}", ttl


def list_files(settings: Settings, user_id: int, client: Any) -> list[dict[str, Any]]:
    account_url, _, container = split_container_url(settings)
    token = azure_identity.get_token(STORAGE_RESOURCE, client)
    r = client.get(
        f"{account_url}/{container}",
        params={"restype": "container", "comp": "list", "prefix": user_prefix(user_id), "maxresults": "200"},
        headers={"Authorization": f"Bearer {token}", "x-ms-version": API_VERSION},
    )
    r.raise_for_status()
    root = ET.fromstring(r.text.lstrip("﻿"))  # noqa: S314
    out = []
    for b in root.iter("Blob"):
        name = _text(b, "Name")
        props = b.find("Properties")
        out.append({
            "blob": name,
            "name": display_name(name),
            "size": int(_text(props, "Content-Length") or 0) if props is not None else 0,
            "last_modified": _text(props, "Last-Modified") if props is not None else "",
        })  # fmt: skip
    out.sort(key=lambda x: x["last_modified"], reverse=True)
    return out


