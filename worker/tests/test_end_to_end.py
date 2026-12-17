"""Full pipeline with a fake Claude and fake YouTube, a real database, and your real
ReelFactory reel standing in for the render. Proves: nothing publishes before the
human approves, and everything after approval runs on its own."""
import json
import shutil
from pathlib import Path

import pytest

from conftest import OWNER, REAL_REEL
from studio import pipeline

def _good():
    """The real reel's own screenplay, as the 'approved script' the render must match."""
    from studio.reelfactory import import_reel
    sp = import_reel(REAL_REEL)["screenplay"]
    sp.update(target_seconds=52, youtube_title="Why you overthink (and the 10-minute fix)",
              description="Based on de Berker et al. 2016.", tags=["psychology"])
    return sp


GOOD = _good() if Path(REAL_REEL).exists() else {"scenes": [{"narration": ""}]}
LEAKY = json.loads(json.dumps(GOOD))
LEAKY["scenes"][0]["narration"] = "SCENE 1 VISUAL DIRECTION: " + LEAKY["scenes"][0]["narration"]


class FakeClaude:
    def __init__(self, scripts):
        self.scripts = list(scripts)
        self.calls = []

    def research(self, **kw):
        self.calls.append("research")
        return "de Berker et al. 2016, Nature Communications, https://pubmed.ncbi.nlm.nih.gov/27020312/"

    def screenplay(self, **kw):
        self.calls.append(("screenplay", kw.get("revise_note")))
        sp = json.loads(json.dumps(self.scripts.pop(0)))
        sp.update(format=kw["fmt"], brand=kw["brand"])
        return sp

    def review(self, **kw):
        self.calls.append("review")
        return {"verdict": "pass", "problems": []}


class FakeYouTube:
    def __init__(self):
        self.uploads = []

    def upload(self, **kw):
        self.uploads.append(kw)
        return {"external_id": "abc123", "url": "https://youtu.be/abc123", "privacy": "private"}

    def verify(self, vid):
        return {"exists": True, "privacy": "private"}


@pytest.mark.skipif(not Path(REAL_REEL).exists(), reason="real reel not staged")
def test_pipeline_end_to_end(human, worker, tmp_path):
    human.execute("insert into settings(owner) values (%s)", (OWNER,))
    ch = human.execute("insert into channels(slug,name,brand,platform) values"
                       " ('whywedo-yt','Why We Do','psychology','youtube') returning *").fetchone()
    t = human.execute("insert into topics(channel_id,title,angle,evidence,status) values"
                      " (%s,'Why we overthink','uncertainty','de Berker 2016','approved') returning *",
                      (ch["id"],)).fetchone()
    v = human.execute("insert into videos(channel_id,topic_id,format,title) values (%s,%s,'short','Why we overthink')"
                      " returning *", (ch["id"], t["id"])).fetchone()
    human.execute("insert into jobs(owner,video_id,kind) values (%s,%s,'research')", (OWNER, v["id"]))

    claude = FakeClaude([LEAKY, GOOD])
    yt = FakeYouTube()
    rf_root = tmp_path / "ReelFactory"
    ctx = pipeline.Ctx(conn=worker, claude_factory=lambda o: claude, reelfactory_root=str(rf_root),
                       youtube=yt, uploader=lambda p, k: k, signed_url=lambda k: "https://signed/" + k)

    def step(kinds):
        worker.execute("update jobs set run_after=now() where status='queued'")
        return pipeline.run_once(ctx, "test", kinds)

    assert step(["research"])["ok"]
    assert step(["script"])["result"]["version"] == 1
    r = step(["script_qa"])                       # leaky narration is caught and sent back
    assert r["result"] == {"passed": False, "sent_back": True}
    assert step(["script"])["result"]["version"] == 2
    assert step(["script_qa"])["result"]["passed"] is True
    revise_note = [c for c in claude.calls if isinstance(c, tuple)][1][1]
    assert "production label" in revise_note or "scene number" in revise_note

    # render: first pass hands a brief to ReelFactory and waits
    step(["render"])
    slug = "why-you-overthink-and-the-10-minute-fix-v2"
    brief = rf_root / "inbox" / slug
    assert (brief / "voice.txt").read_text().startswith("Overthinking is your brain")
    assert "VISUAL" not in (brief / "voice.txt").read_text()
    assert pipeline.run_once(ctx, "test", ["render"]) is None   # waiting 10 min, no attempt burned

    # simulate ReelFactory finishing: use the real reel as the output
    out = rf_root / "reels" / slug
    shutil.copytree(REAL_REEL, out)
    meta = json.loads((out / "reel.json").read_text())
    meta["name"] = slug
    (out / "reel.json").write_text(json.dumps(meta))
    (out / "out" / "why-we-overthink.mp4").rename(out / "out" / f"{slug}.mp4")
    (out / "out" / f"{slug}.preview.mp4").unlink(missing_ok=True)

    assert step(["render"])["ok"]
    r = step(["video_qa"])
    assert r["result"] == {"passed": True}, r
    vid = worker.execute("select status, current_version from videos where id=%s", (v["id"],)).fetchone()
    assert vid == {"status": "awaiting_approval", "current_version": 2}

    # nothing can publish yet
    assert step(["publish"]) is None
    assert yt.uploads == []

    # the human approves; publish runs by itself
    human.execute("select decide_video(%s,'approved')", (v["id"],))
    r = step(["publish"])
    assert r["ok"], r
    assert yt.uploads[0]["privacy"] == "private" and yt.uploads[0]["made_for_kids"] is False
    pub = worker.execute("select * from publications where video_id=%s", (v["id"],)).fetchone()
    assert pub["status"] == "uploaded" and pub["url"] == "https://youtu.be/abc123"
    assert worker.execute("select status from videos where id=%s", (v["id"],)).fetchone()["status"] == "published"
