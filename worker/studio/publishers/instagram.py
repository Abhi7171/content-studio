"""Instagram Reels via the official Instagram Graph API (Content Publishing).

Flow: create a REELS container from a public video URL (a short-lived signed
Supabase Storage URL), wait until it is FINISHED, then publish it.
"""
from __future__ import annotations

import os
import time
from typing import Any

import httpx

GRAPH = "https://graph.facebook.com/v25.0"


def publish_reel(*, video_url: str, caption: str, cover_url: str | None = None,
                 ig_user_id: str | None = None, token: str | None = None,
                 http: httpx.Client | None = None, poll_s: float = 5, timeout_s: float = 600) -> dict[str, Any]:
    ig = ig_user_id or os.environ["IG_USER_ID"]
    tok = token or os.environ["IG_ACCESS_TOKEN"]
    c = http or httpx.Client(timeout=60)
    params = {"media_type": "REELS", "video_url": video_url, "caption": caption[:2200],
              "share_to_feed": "true", "access_token": tok}
    if cover_url:
        params["cover_url"] = cover_url
    r = c.post(f"{GRAPH}/{ig}/media", data=params)
    r.raise_for_status()
    container = r.json()["id"]
    waited = 0.0
    while True:
        s = c.get(f"{GRAPH}/{container}", params={"fields": "status_code,status", "access_token": tok}).json()
        code = s.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram container {code}: {s.get('status')}")
        if waited >= timeout_s:
            raise TimeoutError("Instagram is still processing the video")
        time.sleep(poll_s)
        waited += poll_s
    p = c.post(f"{GRAPH}/{ig}/media_publish", data={"creation_id": container, "access_token": tok})
    p.raise_for_status()
    media_id = p.json()["id"]
    link = c.get(f"{GRAPH}/{media_id}", params={"fields": "permalink", "access_token": tok}).json().get("permalink")
    return {"external_id": media_id, "url": link, "privacy": "public"}
