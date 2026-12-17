"""Job handlers. Each takes (ctx, job) and returns a result dict.

Cloud worker (Railway):  research, script, script_qa, track
PC agent (your Windows PC, next to ReelFactory):  render, video_qa, publish
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from . import db
from .qa import script_qa, video_qa
from .screenplay import narration_for_tts

CLOUD_KINDS = ["research", "script", "script_qa", "track"]
PC_KINDS = ["render", "video_qa", "publish"]
MAX_AUTO_REWRITES = 2


@dataclass
class Ctx:
    conn: Any
    claude_factory: Callable[[str], Any] | None = None    # owner -> Claude
    reelfactory_root: str | None = None
    uploader: Callable[[str, str], str] | None = None      # (local path, key) -> storage key
    signed_url: Callable[[str], str] | None = None
    youtube: Any = None
    instagram: Any = None


def _settings(conn, owner: str) -> dict[str, Any]:
    row = conn.execute("select * from settings where owner = %s", (owner,)).fetchone()
    return row or {"default_model": "claude-sonnet-5-5", "check_model": "claude-haiku-5-5", "usd_inr": 90}


def _version(conn, video_id: str, version: int) -> dict[str, Any] | None:
    return conn.execute("select * from video_versions where video_id=%s and version=%s",
                        (video_id, version)).fetchone()


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


# ------------------------------------------------------------------ cloud handlers
def research(ctx: Ctx, job: dict[str, Any]) -> dict[str, Any]:
    v = db.video(ctx.conn, job["video_id"])
    t = ctx.conn.execute("select * from topics where id=%s", (v["topic_id"],)).fetchone() or {}
    st = _settings(ctx.conn, v["owner"])
    notes = ctx.claude_factory(v["owner"]).research(
        job_id=job["id"], model=st["default_model"], brand=v["brand"], title=v["title"],
        angle=t.get("angle") or "", evidence=t.get("evidence") or "")
    db.set_status(ctx.conn, v["id"], "scripting")
    db.enqueue(ctx.conn, v["owner"], v["id"], "script", {"research": notes})
    return {"chars": len(notes)}


def script(ctx: Ctx, job: dict[str, Any]) -> dict[str, Any]:
    v = db.video(ctx.conn, job["video_id"])
    st = _settings(ctx.conn, v["owner"])
    p = job["payload"] or {}
    prev = None
    if p.get("revise_from") is not None:
        pv = _version(ctx.conn, v["id"], int(p["revise_from"]))
        prev = pv and pv["screenplay"]
    research_notes = p.get("research") or (prev or {}).get("research_notes", "")
    sp = ctx.claude_factory(v["owner"]).screenplay(
        job_id=job["id"], model=st["default_model"], brand=v["brand"], fmt=v["format"], title=v["title"],
        research=research_notes, revise_note=p.get("note"), previous=prev)
    sp["research_notes"] = research_notes
    new_ver = v["current_version"] + 1
    with ctx.conn.transaction():
        ctx.conn.execute(
            "insert into video_versions(video_id, version, screenplay, narration) values (%s,%s,%s::jsonb,%s)",
            (v["id"], new_ver, json.dumps(sp), narration_for_tts(sp)))
        ctx.conn.execute(
            "update videos set current_version=%s, status='script_qa', title=%s, description=%s, tags=%s where id=%s",
            (new_ver, sp.get("youtube_title") or v["title"], sp.get("description", ""), sp.get("tags", []), v["id"]))
        db.enqueue(ctx.conn, v["owner"], v["id"], "script_qa",
                   {"version": new_ver, "rewrites": int(p.get("rewrites", 0))})
    return {"version": new_ver, "scenes": len(sp.get("scenes", []))}


def script_qa_job(ctx: Ctx, job: dict[str, Any]) -> dict[str, Any]:
    v = db.video(ctx.conn, job["video_id"])
    p = job["payload"]
    ver = _version(ctx.conn, v["id"], int(p["version"]))
    sp = ver["screenplay"]
    rep = script_qa(sp, v["brand"])
    review = None
    if rep.passed and ctx.claude_factory:
        st = _settings(ctx.conn, v["owner"])
        review = ctx.claude_factory(v["owner"]).review(job_id=job["id"], model=st["check_model"],
                                                       brand=v["brand"], screenplay=sp)
        if review.get("verdict") != "pass":
            for prob in review.get("problems", []):
                rep.add("error", "reviewer", prob.get("problem", ""), prob.get("scene"))
    report = {"script": rep.as_dict(), "review": review}
    ctx.conn.execute("update video_versions set qa_report = qa_report || %s::jsonb where id=%s",
                     (json.dumps(report), ver["id"]))
    if rep.passed:
        db.set_status(ctx.conn, v["id"], "render")
        db.enqueue(ctx.conn, v["owner"], v["id"], "render", {"version": ver["version"]})
        return {"passed": True}
    rewrites = int(p.get("rewrites", 0))
    if rewrites < MAX_AUTO_REWRITES:
        note = "; ".join(f"[{i.scene or 'all'}] {i.message}" for i in rep.issues if i.level == "error")
        db.set_status(ctx.conn, v["id"], "scripting")
        db.enqueue(ctx.conn, v["owner"], v["id"], "script",
                   {"revise_from": ver["version"], "note": "Fix these QA failures: " + note, "rewrites": rewrites + 1})
        return {"passed": False, "sent_back": True}
    db.set_status(ctx.conn, v["id"], "failed")
    return {"passed": False, "sent_back": False}


# ------------------------------------------------------------------ PC handlers
def render(ctx: Ctx, job: dict[str, Any]) -> dict[str, Any]:
    """Hand the screenplay to ReelFactory, or pick up a finished render."""
    from .reelfactory import write_brief
    v = db.video(ctx.conn, job["video_id"])
    ver = int(job["payload"]["version"])
    vv = _version(ctx.conn, v["id"], ver)
    slug = job["payload"].get("slug") or f"{_slug(v['title'])}-v{ver}"
    root = Path(ctx.reelfactory_root or os.environ["REELFACTORY_ROOT"])
    out = root / "reels" / slug / "out" / f"{slug}.mp4"
    if out.exists():
        db.enqueue(ctx.conn, v["owner"], v["id"], "video_qa", {"version": ver, "reel_dir": str(out.parent.parent)})
        return {"rendered": str(out)}
    brief = write_brief(root, slug, vv["screenplay"])
    # Not finished yet: re-check in 10 minutes without burning an attempt.
    ctx.conn.execute("update jobs set status='queued', attempts=attempts-1, locked_by=null, locked_at=null,"
                     " run_after=now()+interval '10 minutes', result=%s::jsonb where id=%s",
                     (json.dumps({"brief": str(brief), "waiting_for": str(out)}), job["id"]))
    return {"_requeued": True}


def video_qa_job(ctx: Ctx, job: dict[str, Any]) -> dict[str, Any]:
    from .reelfactory import import_reel
    v = db.video(ctx.conn, job["video_id"])
    ver = int(job["payload"]["version"])
    reel = import_reel(job["payload"]["reel_dir"])
    vv = _version(ctx.conn, v["id"], ver)
    rep, facts = video_qa(reel["video_path"], v["format"], reel["subtitles_srt"], vv["screenplay"])
    preview_key = thumb_key = None
    if rep.passed and ctx.uploader:
        preview_key = ctx.uploader(_preview(reel["video_path"]), f"{v['id']}/v{ver}/preview.mp4")
        thumb_key = ctx.uploader(reel["cover_path"], f"{v['id']}/v{ver}/cover.jpg")
    ctx.conn.execute(
        "update video_versions set video_path=%s, preview_path=%s, thumbnail_path=%s, subtitles_srt=%s,"
        " duration_s=%s, width=%s, height=%s, qa_passed=%s, qa_report = qa_report || %s::jsonb where id=%s",
        (reel["video_path"], preview_key, thumb_key, reel["subtitles_srt"], facts.get("duration_s"),
         facts.get("width"), facts.get("height"), rep.passed,
         json.dumps({"video": rep.as_dict(), "facts": {k: facts[k] for k in facts if k not in ("black", "frozen")}}),
         vv["id"]))
    db.set_status(ctx.conn, v["id"], "awaiting_approval" if rep.passed else "failed")
    return {"passed": rep.passed}


def _preview(path: str) -> str:
    """540p H.264 preview for the approval centre (keeps storage small)."""
    import subprocess
    outp = str(Path(path).with_suffix(".preview.mp4"))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-vf", "scale=-2:960",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-c:a", "aac", "-b:a", "96k", outp],
                   check=True)
    return outp


def publish(ctx: Ctx, job: dict[str, Any]) -> dict[str, Any]:
    v = db.video(ctx.conn, job["video_id"])
    ver = int(job["payload"]["version"])
    # Belt and braces: the database already refuses this job without approval.
    if not db.has_approval(ctx.conn, v["id"], ver):
        raise PermissionError("no human approval for this version")
    vv = _version(ctx.conn, v["id"], ver)
    pub = ctx.conn.execute(
        "insert into publications(video_id, version, platform) values (%s,%s,%s) returning id",
        (v["id"], ver, v["platform"])).fetchone()
    db.set_status(ctx.conn, v["id"], "publishing")
    try:
        if v["platform"] == "youtube":
            res = ctx.youtube.upload(path=vv["video_path"], title=v["title"], description=v["description"],
                                     tags=v["tags"], made_for_kids=v["made_for_kids"],
                                     thumbnail=None, privacy="private")
            check = ctx.youtube.verify(res["external_id"])
            if not check.get("exists"):
                raise RuntimeError("upload not found on YouTube after upload")
        else:
            # Instagram fetches the video from a URL: upload the master, sign a short-lived link.
            key = ctx.uploader(vv["video_path"], f"{v['id']}/v{ver}/master.mp4")
            cover = ctx.signed_url(vv["thumbnail_path"]) if vv.get("thumbnail_path") else None
            res = ctx.instagram.publish_reel(video_url=ctx.signed_url(key), caption=v["description"],
                                             cover_url=cover)
    except Exception as e:
        ctx.conn.execute("update publications set status='failed', error=%s where id=%s", (str(e)[:2000], pub["id"]))
        db.set_status(ctx.conn, v["id"], "approved")
        raise
    ctx.conn.execute(
        "update publications set status=%s, external_id=%s, url=%s, privacy=%s, published_at=now(), verified_at=now()"
        " where id=%s",
        ("live" if res["privacy"] == "public" else "uploaded", res["external_id"], res["url"], res["privacy"], pub["id"]))
    db.set_status(ctx.conn, v["id"], "published")
    return res


HANDLERS: dict[str, Callable[[Ctx, dict[str, Any]], dict[str, Any]]] = {
    "research": research, "script": script, "script_qa": script_qa_job,
    "render": render, "video_qa": video_qa_job, "publish": publish,
}


def run_once(ctx: Ctx, worker: str, kinds: list[str]) -> dict[str, Any] | None:
    job = db.claim(ctx.conn, worker, kinds)
    if not job:
        return None
    try:
        res = HANDLERS[job["kind"]](ctx, job)
        if not res.get("_requeued"):
            db.complete(ctx.conn, job["id"], res)
        return {"job": job["id"], "kind": job["kind"], "ok": True, "result": res}
    except Exception as e:  # noqa: BLE001 — every failure is recorded and retried
        state = db.fail(ctx.conn, job["id"], f"{type(e).__name__}: {e}")
        return {"job": job["id"], "kind": job["kind"], "ok": False, "error": str(e), "state": state}
