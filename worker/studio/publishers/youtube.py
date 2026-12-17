"""YouTube upload via the official Data API v3 (OAuth, youtube.upload scope).

Uploads go up as PRIVATE. Until the Google Cloud project passes YouTube's API
compliance audit, YouTube keeps API uploads private anyway; after the audit the
worker can set the approved privacy directly. Made-for-kids is set explicitly.
"""
from __future__ import annotations

import os
from typing import Any


def _service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
        scopes=["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"],
    )
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def upload(*, path: str, title: str, description: str, tags: list[str], made_for_kids: bool,
           thumbnail: str | None = None, publish_at_iso: str | None = None,
           privacy: str = "private", category_id: str = "27", service: Any = None) -> dict[str, Any]:
    from googleapiclient.http import MediaFileUpload
    yt = service or _service()
    status: dict[str, Any] = {"privacyStatus": privacy, "selfDeclaredMadeForKids": made_for_kids,
                              "containsSyntheticMedia": True}
    if publish_at_iso and privacy == "private":
        status["publishAt"] = publish_at_iso   # YouTube makes it public at that time (audited projects)
    body = {"snippet": {"title": title[:100], "description": description[:5000], "tags": tags[:15],
                        "categoryId": category_id, "defaultLanguage": "en"},
            "status": status}
    media = MediaFileUpload(path, chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/*")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid = resp["id"]
    if thumbnail:
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(thumbnail)).execute()
    return {"external_id": vid, "url": f"https://youtu.be/{vid}", "privacy": resp["status"]["privacyStatus"]}


def verify(video_id: str, service: Any = None) -> dict[str, Any]:
    yt = service or _service()
    r = yt.videos().list(part="status,processingDetails", id=video_id).execute()
    if not r.get("items"):
        return {"exists": False}
    st = r["items"][0]["status"]
    return {"exists": True, "privacy": st.get("privacyStatus"), "upload_status": st.get("uploadStatus"),
            "made_for_kids": st.get("madeForKids")}
