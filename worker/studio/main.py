"""Entry points.

  python -m studio.main cloud          # Railway: research, scripts, script QA
  python -m studio.main pc             # Your PC: render hand-off, video QA, publishing
  python -m studio.main import-reel <channel-slug> <ReelFactory reel folder>
"""
from __future__ import annotations

import json
import os
import signal
import socket
import sys
import time

from . import db, pipeline

_stop = False


def _sigterm(*_):
    global _stop
    _stop = True


def _ctx(conn) -> pipeline.Ctx:
    from .ai import Claude

    def claude_for(owner: str) -> Claude:
        st = conn.execute("select usd_inr from settings where owner=%s", (owner,)).fetchone()
        return Claude(owner,
                      budget_left=lambda: db.budget_left_inr(conn, owner),
                      log=lambda **kw: db.log_cost(conn, owner, **kw),
                      usd_inr=float(st["usd_inr"]) if st else 90.0)

    ctx = pipeline.Ctx(conn=conn, claude_factory=claude_for,
                       reelfactory_root=os.environ.get("REELFACTORY_ROOT"))
    if os.environ.get("SUPABASE_URL"):
        from . import storage
        ctx.uploader, ctx.signed_url = storage.upload, storage.signed_url
    if os.environ.get("YOUTUBE_REFRESH_TOKEN"):
        from .publishers import youtube
        ctx.youtube = youtube
    if os.environ.get("IG_ACCESS_TOKEN"):
        from .publishers import instagram
        ctx.instagram = instagram
    return ctx


def _check_schema(conn) -> None:
    """Fail fast, with a readable message, if DATABASE_URL points at the wrong database."""
    from urllib.parse import urlparse
    u = urlparse(os.environ.get("DATABASE_URL", ""))
    where = f"host={u.hostname} user={u.username} db={u.path.lstrip('/')}"
    ok = conn.execute("select to_regprocedure('public.claim_job(text, job_kind[])') is not null as ok").fetchone()["ok"] \
        if conn.execute("select to_regtype('public.job_kind') is not null as t").fetchone()["t"] else False
    print(f"connected to {where}", flush=True)
    if not ok:
        sys.exit(f"DATABASE_URL ({where}) has no Content Studio schema. "
                 f"Expected the Supabase project 'content-studio' (user postgres.wportdianuohqybzxtus).")


def loop(kinds: list[str], idle_s: float = 15) -> None:
    signal.signal(signal.SIGTERM, _sigterm)
    conn = db.connect()
    _check_schema(conn)
    ctx = _ctx(conn)
    name = f"{socket.gethostname()}:{os.getpid()}"
    print(f"worker {name} handling {kinds}", flush=True)
    last_recover = 0.0
    while not _stop:
        if time.time() - last_recover > 300:
            n = conn.execute("select requeue_stale_jobs() as n").fetchone()["n"]
            if n:
                print(f"requeued {n} stale jobs", flush=True)
            last_recover = time.time()
        out = pipeline.run_once(ctx, name, kinds)
        if out:
            print(json.dumps(out, default=str), flush=True)
        else:
            time.sleep(idle_s)


def import_reel_cmd(channel_slug: str, reel_dir: str) -> None:
    """Register a finished ReelFactory reel as a video awaiting QA and your approval."""
    from .qa import script_qa, video_qa
    from .reelfactory import import_reel
    conn = db.connect()
    ch = conn.execute("select * from channels where slug=%s", (channel_slug,)).fetchone()
    if not ch:
        sys.exit(f"no channel {channel_slug!r}")
    r = import_reel(reel_dir)
    srep = script_qa(r["screenplay"], ch["brand"])
    vrep, facts = video_qa(r["video_path"], "reel", r["subtitles_srt"], r["screenplay"])
    passed = srep.passed and vrep.passed
    with conn.transaction():
        vid = conn.execute(
            "insert into videos(owner, channel_id, format, title, description, tags, status, current_version)"
            " values (%s,%s,'reel',%s,%s,%s,'video_qa',1) returning id",
            (ch["owner"], ch["id"], r["screenplay"]["title"], r["caption"] + "\n\n" + " ".join(r["hashtags"]),
             [h.lstrip("#") for h in r["hashtags"]])).fetchone()["id"]
        conn.execute(
            "insert into video_versions(video_id, version, screenplay, narration, video_path, subtitles_srt,"
            " duration_s, width, height, qa_passed, qa_report, thumbnail_path)"
            " values (%s,1,%s::jsonb,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s)",
            (vid, json.dumps(r["screenplay"]), r["narration"], r["video_path"], r["subtitles_srt"],
             facts.get("duration_s"), facts.get("width"), facts.get("height"), passed,
             json.dumps({"script": srep.as_dict(), "video": vrep.as_dict()}), r["cover_path"]))
        conn.execute("update videos set status=%s where id=%s", ("awaiting_approval" if passed else "failed", vid))
    if passed and os.environ.get("SUPABASE_URL"):
        from . import storage
        from .pipeline import _preview
        pk = storage.upload(_preview(r["video_path"]), f"{vid}/v1/preview.mp4")
        tk = storage.upload(r["cover_path"], f"{vid}/v1/cover.jpg")
        conn.execute("update video_versions set preview_path=%s, thumbnail_path=%s where video_id=%s and version=1",
                     (pk, tk, vid))
    print(json.dumps({"video_id": str(vid), "qa_passed": passed,
                      "issues": srep.as_dict()["issues"] + vrep.as_dict()["issues"]}, indent=2))


def main(argv: list[str]) -> None:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return
    if argv[0] == "cloud":
        loop(pipeline.CLOUD_KINDS)
    elif argv[0] == "pc":
        loop(pipeline.PC_KINDS, idle_s=30)
    elif argv[0] == "import-reel":
        import_reel_cmd(argv[1], argv[2])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
