"""Backblaze B2 sink for the prospective archive (native B2 API).

Credentials are never read here: requests to api.backblazeb2.com carry a placeholder Basic header that the
environment's network proxy replaces with the stored key (scheduler secret store). Object Lock retention is the
bucket's default (set when the bucket is created). Keys: <dataset>/YYYY/MM/YYYY-MM-DD.parquet and
manifest/YYYY/MM/YYYY-MM-DD.json (sha256 per object). Re-uploads create new immutable versions."""
from __future__ import annotations

import base64
import hashlib
import json
import urllib.parse
import urllib.request

API = "https://api.backblazeb2.com/b2api/v3/b2_authorize_account"
_PLACEHOLDER = "Basic " + base64.b64encode(b"proxy:injects").decode()


def _req(url, data=None, headers=None, method=None):
    r = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    with urllib.request.urlopen(r, timeout=120) as f:
        return f.read()


def authorize() -> dict:
    a = json.loads(_req(API, headers={"Authorization": _PLACEHOLDER}))
    st = a["apiInfo"]["storageApi"]
    if not st.get("bucketId"):
        raise RuntimeError("the B2 key must be restricted to the archive bucket")
    return {"token": a["authorizationToken"], "api": st["apiUrl"], "dl": st["downloadUrl"],
            "bucket_id": st["bucketId"], "bucket": st["bucketName"], "caps": st.get("capabilities", [])}


def upload(auth: dict, key: str, data: bytes, ctype: str = "application/octet-stream") -> dict:
    u = json.loads(_req(f"{auth['api']}/b2api/v3/b2_get_upload_url?bucketId={auth['bucket_id']}",
                        headers={"Authorization": auth["token"]}))
    h = {"Authorization": u["authorizationToken"], "X-Bz-File-Name": urllib.parse.quote(key),
         "Content-Type": ctype, "X-Bz-Content-Sha1": hashlib.sha1(data).hexdigest(),
         "X-Bz-Info-sha256": hashlib.sha256(data).hexdigest()}
    r = json.loads(_req(u["uploadUrl"], data=data, headers=h, method="POST"))
    return {"key": key, "file_id": r["fileId"], "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def download(auth: dict, key: str) -> bytes:
    return _req(f"{auth['dl']}/file/{auth['bucket']}/{urllib.parse.quote(key)}", headers={"Authorization": auth["token"]})
