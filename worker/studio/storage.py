"""Supabase Storage via its REST API (service key, server-side only)."""
from __future__ import annotations

import mimetypes
import os

import httpx

BUCKET = os.environ.get("STORAGE_BUCKET", "media")


def _base() -> tuple[str, dict[str, str]]:
    url = os.environ["SUPABASE_URL"].rstrip("/")
    key = os.environ.get("SUPABASE_SECRET_KEY") or os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    if key.startswith("sb_secret_"):
        # New-style secret keys are not JWTs: they go in the apikey header only.
        return url, {"apikey": key}
    return url, {"Authorization": f"Bearer {key}", "apikey": key}


def upload(local_path: str, key: str) -> str:
    url, h = _base()
    ctype = mimetypes.guess_type(local_path)[0] or "application/octet-stream"
    with open(local_path, "rb") as f:
        r = httpx.post(f"{url}/storage/v1/object/{BUCKET}/{key}", content=f.read(),
                       headers={**h, "Content-Type": ctype, "x-upsert": "true"}, timeout=600)
    r.raise_for_status()
    return key


def signed_url(key: str, expires_s: int = 3600) -> str:
    url, h = _base()
    r = httpx.post(f"{url}/storage/v1/object/sign/{BUCKET}/{key}", json={"expiresIn": expires_s}, headers=h, timeout=30)
    r.raise_for_status()
    return url + "/storage/v1" + r.json()["signedURL"]
