from __future__ import annotations

import logging

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field

from .. import azure_identity
from ..deps import CurrentUser
from ..errors import AppError, not_found
from ..services import files as svc

log = logging.getLogger("eventflow")
router = APIRouter(prefix="/api/files", tags=["files"])


class UploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    size: int = Field(ge=1)
    content_type: str = Field(default="application/octet-stream", max_length=100)


def _settings(request: Request):
    s = request.app.state.settings
    if not s.uploads_enabled:
        raise not_found("Not found")
    return s


def _storage_down(exc: Exception) -> AppError:
    log.warning("file storage failed: %s", type(exc).__name__)
    return AppError(503, "INTERNAL", "File storage is temporarily unavailable")


@router.get("")
def list_my_files(request: Request, user: CurrentUser):
    s = _settings(request)
    try:
        with azure_identity.http_client() as client:
            items = svc.list_files(s, user.id, client)
    except Exception as exc:
        raise _storage_down(exc) from exc
    return {"items": items, "max_bytes": s.upload_max_bytes}


@router.post("/upload-url", status_code=201)
def upload_url(body: UploadRequest, request: Request, user: CurrentUser):
    s = _settings(request)
    if body.size > s.upload_max_bytes:
        raise AppError(413, "VALIDATION_ERROR", f"File is too large (limit {s.upload_max_bytes // (1024 * 1024)} MB)")
    blob = svc.new_blob_name(user.id, body.filename)
    try:
        with azure_identity.http_client() as client:
            url, ttl = svc.sas_url(s, blob, "cw", client)  # create + write only
    except Exception as exc:
        raise _storage_down(exc) from exc
    return {"blob": blob, "upload_url": url, "expires_in": ttl, "headers": {"x-ms-blob-type": "BlockBlob", "Content-Type": body.content_type}}


@router.get("/download-url")
def download_url(request: Request, user: CurrentUser, blob: str = Query(..., min_length=3, max_length=300)):
    s = _settings(request)
    if not svc.owns(user.id, blob):
        raise not_found("File not found")  # same answer for "not yours" and "does not exist"
    try:
        with azure_identity.http_client() as client:
            url, ttl = svc.sas_url(s, blob, "r", client)
    except Exception as exc:
        raise _storage_down(exc) from exc
    return {"url": url, "expires_in": ttl}
