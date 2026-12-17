"""Bridge to ReelFactory reels on your PC.

* ``import_reel`` turns a finished ReelFactory reel folder into a screenplay,
  narration, subtitles (from the voice take's word timing) and publish metadata.
* ``write_brief`` hands an approved screenplay to ReelFactory as a reel brief.
"""
from __future__ import annotations

import glob
import json
import re
from pathlib import Path
from typing import Any

from .screenplay import SPOKEN_FORM

# ------------------------------------------------------------------ subtitles from timing
def _display_units(voice_text: str) -> list[tuple[str, str]]:
    """Split ReelFactory voiceText into (display, spoken) chunks."""
    out: list[tuple[str, str]] = []
    pos = 0
    for m in SPOKEN_FORM.finditer(voice_text):
        if m.start() > pos:
            plain = voice_text[pos:m.start()]
            out.append((plain, plain))
        out.append((m.group(1), m.group(2)))
        pos = m.end()
    if pos < len(voice_text):
        out.append((voice_text[pos:], voice_text[pos:]))
    return out


def _fmt(t: float) -> str:
    t = max(t, 0.0)
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}"


def srt_from_take(reel_dir: str | Path, max_chars: int = 42) -> str:
    reel = Path(reel_dir)
    take_path = sorted(glob.glob(str(reel / "voice" / "takes" / "*" / "take.json")))[-1]
    take = json.loads(Path(take_path).read_text(encoding="utf-8"))
    times = json.loads((Path(take_path).parent / "times.json").read_text(encoding="utf-8"))
    cut = json.loads((reel / "voice" / "cut.json").read_text(encoding="utf-8"))
    speed = float(cut.get("speed", 1.0))
    segs = cut["segments"]  # [raw_start, raw_end, out_start]

    def to_out(t: float) -> float:
        best = segs[0]
        for s in segs:
            if s[0] <= t:
                best = s
        return best[2] + (min(t, best[1]) - best[0]) / speed

    chars = times["characters"]
    starts = times["character_start_times_seconds"]
    ends = times["character_end_times_seconds"]
    spoken_all = "".join(chars)

    # walk display units, consuming spoken characters (whitespace-normalised, as the TTS did)
    words: list[tuple[str, float, float]] = []
    ci = 0
    norm_voice = re.sub(r"\s+", " ", take["voiceText"]).strip()
    for disp, spok in _display_units(norm_voice):
        for dw, sw in _pair_words(disp, spok):
            # find sw in spoken text from ci
            j = spoken_all.find(sw, ci) if sw else -1
            if j < 0:
                continue
            k = j + len(sw) - 1
            words.append((dw, starts[j], ends[k]))
            ci = k + 1

    merged: list[tuple[str, float, float]] = []
    for w in words:  # glue punctuation that follows a spoken form ("50%" + ".")
        if merged and re.fullmatch(r"[^\w]+", w[0]):
            p0 = merged[-1]
            merged[-1] = (p0[0] + w[0], p0[1], max(p0[2], w[2]))
        else:
            merged.append(w)
    words = merged

    cues: list[tuple[float, float, str]] = []
    cur: list[tuple[str, float, float]] = []
    for w in words:
        line = " ".join(x[0] for x in cur + [w])
        if cur and (len(line) > max_chars):
            cues.append((to_out(cur[0][1]), to_out(cur[-1][2]), " ".join(x[0] for x in cur)))
            cur = []
        cur.append(w)
        if re.search(r"[.!?]$", w[0]):
            cues.append((to_out(cur[0][1]), to_out(cur[-1][2]), " ".join(x[0] for x in cur)))
            cur = []
    if cur:
        cues.append((to_out(cur[0][1]), to_out(cur[-1][2]), " ".join(x[0] for x in cur)))
    # no overlaps
    fixed = []
    for i, (a, b, t) in enumerate(cues):
        if fixed and a < fixed[-1][1]:
            a = fixed[-1][1]
        fixed.append((a, max(b, a + 0.3), t))
    return "\n".join(f"{i}\n{_fmt(a)} --> {_fmt(b)}\n{t}\n" for i, (a, b, t) in enumerate(fixed, 1))


def _pair_words(disp: str, spok: str) -> list[tuple[str, str]]:
    """Pair display words to spoken words. A spoken form (2016 -> twenty sixteen)
    becomes one display word timed across all its spoken words."""
    dws, sws = disp.split(), spok.split()
    if len(dws) == len(sws):
        return list(zip(dws, sws))
    if len(dws) == 1:
        return [(dws[0], " ".join(sws))]
    return list(zip(dws, sws))


# ------------------------------------------------------------------ import a finished reel
def _plan_scenes(plan_md: str) -> list[dict[str, Any]]:
    scenes = []
    parts = re.split(r"^## \d+ \u00b7 ", plan_md, flags=re.M)[1:]
    for p in parts:
        head = p.splitlines()[0]
        sid = head.split(" \u00b7 ")[0].strip()
        words = re.search(r"^- Words: \"(.+?)\"", p, re.M)
        pic = re.search(r"^- Picture[^:\n]*: (.+?)$", p, re.M)
        scenes.append({"id": sid, "narration": words.group(1) if words else "",
                       "visual": pic.group(1).strip() if pic else ""})
    return scenes


def import_reel(reel_dir: str | Path) -> dict[str, Any]:
    reel = Path(reel_dir)
    meta = json.loads((reel / "reel.json").read_text(encoding="utf-8"))
    script = json.loads((reel / "script.json").read_text(encoding="utf-8"))
    publish = json.loads((reel / "publish.json").read_text(encoding="utf-8"))
    take_path = sorted(glob.glob(str(reel / "voice" / "takes" / "*" / "take.json")))[-1]
    take = json.loads(Path(take_path).read_text(encoding="utf-8"))
    scenes = _plan_scenes((reel / "plan.md").read_text(encoding="utf-8"))

    # spoken forms from the take, applied to each scene's words
    forms = {m.group(1): m.group(0) for m in SPOKEN_FORM.finditer(take["voiceText"])}
    for s in scenes:
        for disp, token in forms.items():
            s["narration"] = re.sub(rf"(?<![\w{{]){re.escape(disp)}(?![\w}}])", token, s["narration"])

    facts = (reel / "facts.md").read_text(encoding="utf-8") if (reel / "facts.md").exists() else ""
    urls = re.findall(r"https?://\S+", facts)
    first_claim = facts.split("\n- ", 1)[1].split("\n")[0] if "\n- " in facts else ""
    for s in scenes:
        if re.search(r"\b(study|percent|%|20\d\d|19\d\d)\b", s["narration"]) and urls:
            s["claims"] = [{"text": first_claim, "source": urls[0], "strength": "established"}]

    out_mp4 = reel / "out" / f"{meta['name']}.mp4"
    return {
        "slug": meta["name"],
        "screenplay": {"title": script.get("title", meta["name"]), "hook": script.get("hook", ""),
                       "format": "reel", "brand": "psychology", "scenes": scenes},
        "narration": take["text"],
        "video_path": str(out_mp4),
        "cover_path": str(reel / publish.get("cover", "out/cover.jpg")),
        "caption": publish.get("caption", ""),
        "hashtags": publish.get("hashtags", []),
        "subtitles_srt": srt_from_take(reel),
        "sources": urls,
    }


# ------------------------------------------------------------------ hand a screenplay to ReelFactory
def write_brief(reelfactory_root: str | Path, slug: str, screenplay: dict[str, Any]) -> Path:
    """Writes inbox/<slug>/ with the script in ReelFactory's own conventions:
    script.txt (display text), voice.txt (with {display|spoken} forms), plan notes per scene."""
    from .screenplay import display
    d = Path(reelfactory_root) / "inbox" / slug
    d.mkdir(parents=True, exist_ok=True)
    narr = [s.get("narration", "") for s in screenplay["scenes"] if s.get("narration")]
    (d / "script.txt").write_text("\n\n".join(display(n) for n in narr) + "\n", encoding="utf-8")
    (d / "voice.txt").write_text("\n\n".join(narr) + "\n", encoding="utf-8")
    lines = [f"# {screenplay.get('title', slug)}", ""]
    for i, s in enumerate(screenplay["scenes"], 1):
        lines += [f"## {i} \u00b7 {s['id']}", "", f"- Words: \"{display(s.get('narration', ''))}\"",
                  f"- Picture: {s.get('visual', '')}"]
        if s.get("on_screen_text"):
            lines.append(f"- On screen: {s['on_screen_text']}")
        if s.get("sound"):
            lines.append(f"- Sound: {s['sound']}")
        lines.append("")
    (d / "brief.md").write_text("\n".join(lines), encoding="utf-8")
    facts = ["# Facts", ""] + [f"- {c.get('text', '')}\n  - {c.get('source', '')}"
                               for s in screenplay["scenes"] for c in s.get("claims") or []]
    (d / "facts.md").write_text("\n".join(facts) + "\n", encoding="utf-8")
    (d / "screenplay.json").write_text(json.dumps(screenplay, indent=2, ensure_ascii=False), encoding="utf-8")
    return d
