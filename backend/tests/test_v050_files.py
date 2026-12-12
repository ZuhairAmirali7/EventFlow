"""v0.5.0 user uploads: user-delegation SAS (signature checked against a reference layout),
ownership rules and the /api/files endpoints. Azure is replaced by an httpx mock transport."""

import base64
import hashlib
import hmac
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from app import azure_identity
from app.config import get_settings
from app.main import create_app
from app.services import files as svc

CONTAINER = "https://stdemo.blob.core.windows.net/uploads"
KEY_VALUE = base64.b64encode(b"k" * 32).decode()
DELEGATION_XML = f"""<?xml version="1.0" encoding="utf-8"?><UserDelegationKey><SignedOid>oid-1</SignedOid>
<SignedTid>tid-1</SignedTid><SignedStart>2026-12-11T10:00:00Z</SignedStart><SignedExpiry>2026-12-11T11:00:00Z</SignedExpiry>
<SignedService>b</SignedService><SignedVersion>2023-11-03</SignedVersion><Value>{KEY_VALUE}</Value></UserDelegationKey>"""
LIST_XML = """<?xml version="1.0"?><EnumerationResults><Blobs>
<Blob><Name>u{uid}/aaaa1111-report.pdf</Name><Properties><Content-Length>1234</Content-Length><Last-Modified>Fri, 11 Dec 2026 10:00:00 GMT</Last-Modified></Properties></Blob>
</Blobs></EnumerationResults>"""


@pytest.fixture
def storage(monkeypatch):
    azure_identity.clear_cache()
    svc.clear_key_cache()
    monkeypatch.setenv("IDENTITY_ENDPOINT", "http://identity.local/msi/token")
    monkeypatch.setenv("IDENTITY_HEADER", "hdr")
    state = {"requests": [], "uid": 0, "fail": False}

    def handler(req: httpx.Request) -> httpx.Response:
        state["requests"].append(req)
        if req.url.host == "identity.local":
            return httpx.Response(200, json={"access_token": "TOK", "expires_on": str(int(time.time()) + 3600)})
        if state["fail"]:
            return httpx.Response(500)
        if req.method == "POST" and req.url.params.get("comp") == "userdelegationkey":
            return httpx.Response(200, text=DELEGATION_XML)
        if req.method == "GET" and req.url.params.get("comp") == "list":
            return httpx.Response(200, text=LIST_XML.format(uid=state["uid"]))
        return httpx.Response(500)

    monkeypatch.setattr(azure_identity, "http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    yield state
    azure_identity.clear_cache()
    svc.clear_key_cache()


@pytest.fixture
def files_client(app):
    a = create_app(get_settings().model_copy(update={"upload_container_url": CONTAINER, "upload_max_bytes": 1000}))
    yield TestClient(a)
    a.state.engine.dispose()


# ------------------------------------------------------------------ pure helpers
def test_sas_signature_matches_documented_layout():
    key = {"SignedOid": "OID", "SignedTid": "TID", "SignedStart": "2026-12-11T10:00:00Z", "SignedExpiry": "2026-12-11T11:00:00Z",
           "SignedService": "b", "SignedVersion": "2023-11-03", "Value": KEY_VALUE}  # fmt: skip
    st = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    se = st + timedelta(minutes=10)
    qs = parse_qs(svc.sign_blob_sas("acct", "uploads", "u7/x.txt", key, "r", st, se))
    # string-to-sign for sv 2020-12-06+ (24 fields), verified against the official SDK's output
    fields = ["r", "2026-12-11T10:00:00Z", "2026-12-11T10:10:00Z", "/blob/acct/uploads/u7/x.txt", "OID", "TID", key["SignedStart"],
              key["SignedExpiry"], "b", "2023-11-03", "", "", "", "", "https", "2022-11-02", "b", "", "", "", "", "", "", ""]  # fmt: skip
    expected = base64.b64encode(hmac.new(base64.b64decode(KEY_VALUE), "\n".join(fields).encode(), hashlib.sha256).digest()).decode()
    assert qs["sig"] == [expected]
    assert qs["sp"] == ["r"] and qs["sr"] == ["b"] and qs["spr"] == ["https"] and qs["sv"] == ["2022-11-02"]


def test_filenames_are_sanitised_and_namespaced():
    assert svc.safe_filename("../../etc/passwd") == "passwd"
    assert svc.safe_filename("C:\\x\\my résumé?.pdf") == "my r_sum_.pdf"
    assert svc.safe_filename("...") == "file"
    name = svc.new_blob_name(7, "a b.txt")
    assert name.startswith("u7/") and name.endswith("-a b.txt") and svc.display_name(name) == "a b.txt"


def test_ownership_rules():
    assert svc.owns(7, "u7/abc-file.txt")
    assert not svc.owns(7, "u70/abc-file.txt")
    assert not svc.owns(7, "u8/abc-file.txt")
    assert not svc.owns(7, "u7/")
    assert not svc.owns(7, "u7/../u8/x")


# ------------------------------------------------------------------ endpoints
def test_disabled_by_default_returns_404(client, f, alice):
    assert client.get("/api/files", headers=f.headers(alice)).status_code == 404
    assert client.post("/api/files/upload-url", headers=f.headers(alice), json={"filename": "a.txt", "size": 5}).status_code == 404


def test_requires_login(files_client, storage):
    assert files_client.get("/api/files").status_code == 401
    assert files_client.post("/api/files/upload-url", json={"filename": "a.txt", "size": 5}).status_code == 401


def test_upload_url_is_write_only_sas_in_users_folder(files_client, storage, f, alice):
    r = files_client.post("/api/files/upload-url", headers=f.headers(alice), json={"filename": "My Report.pdf", "size": 500, "content_type": "application/pdf"})
    assert r.status_code == 201
    body = r.json()
    u = urlsplit(body["upload_url"])
    assert u.scheme == "https" and u.netloc == "stdemo.blob.core.windows.net"
    assert body["blob"].startswith(f"u{alice.id}/") and u.path == f"/uploads/{body['blob'].replace(' ', '%20')}"
    q = parse_qs(u.query)
    assert q["sp"] == ["cw"] and q["sr"] == ["b"] and "sig" in q and "skoid" in q
    assert body["headers"]["x-ms-blob-type"] == "BlockBlob"
    assert body["expires_in"] == 600
    # the managed identity token (not a key) was used to fetch the delegation key
    kreq = [x for x in storage["requests"] if x.url.params.get("comp") == "userdelegationkey"][0]
    assert kreq.headers["authorization"] == "Bearer TOK"


def test_delegation_key_is_cached(files_client, storage, f, alice):
    for _ in range(3):
        assert files_client.post("/api/files/upload-url", headers=f.headers(alice), json={"filename": "a.txt", "size": 5}).status_code == 201
    assert len([x for x in storage["requests"] if x.url.params.get("comp") == "userdelegationkey"]) == 1


def test_upload_size_limit(files_client, storage, f, alice):
    r = files_client.post("/api/files/upload-url", headers=f.headers(alice), json={"filename": "big.bin", "size": 1001})
    assert r.status_code == 413
    assert files_client.post("/api/files/upload-url", headers=f.headers(alice), json={"filename": "", "size": 5}).status_code == 422


def test_list_only_asks_for_own_prefix(files_client, storage, f, alice):
    storage["uid"] = alice.id
    r = files_client.get("/api/files", headers=f.headers(alice))
    assert r.status_code == 200
    item = r.json()["items"][0]
    assert item["name"] == "report.pdf" and item["size"] == 1234 and item["blob"] == f"u{alice.id}/aaaa1111-report.pdf"
    lst = [x for x in storage["requests"] if x.url.params.get("comp") == "list"][0]
    assert lst.url.params["prefix"] == f"u{alice.id}/"


def test_download_url_only_for_owner(files_client, storage, f, alice, bob):
    mine = f"u{alice.id}/aaaa1111-report.pdf"
    ok = files_client.get("/api/files/download-url", params={"blob": mine}, headers=f.headers(alice))
    assert ok.status_code == 200
    assert parse_qs(urlsplit(ok.json()["url"]).query)["sp"] == ["r"]
    other = files_client.get("/api/files/download-url", params={"blob": mine}, headers=f.headers(bob))
    assert other.status_code == 404  # no hint that the file exists
    assert files_client.get("/api/files/download-url", params={"blob": f"u{alice.id}/../u{bob.id}/x"}, headers=f.headers(alice)).status_code == 404


def test_storage_outage_is_a_503_not_a_500(files_client, storage, f, alice):
    storage["fail"] = True
    assert files_client.get("/api/files", headers=f.headers(alice)).status_code == 503
    assert files_client.post("/api/files/upload-url", headers=f.headers(alice), json={"filename": "a.txt", "size": 5}).status_code == 503


def test_csp_allows_browser_upload_to_the_storage_origin(files_client, client):
    origin = "https://" + CONTAINER.split("/")[2]
    assert f"connect-src 'self' {origin};" in files_client.get("/health/live").headers["content-security-policy"]
    assert "connect-src 'self';" in client.get("/health/live").headers["content-security-policy"]
