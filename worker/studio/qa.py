"""Automated quality checks. A video reaches the approval centre only if
every check here passes (errors block, warnings are shown to you)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .screenplay import Report, display, narration_for_tts, subtitle_text, validate_screenplay

# ------------------------------------------------------------------ brand-specific script QA
KIDS_BANNED = re.compile(
    r"\b(kill\w*|die[ds]?|dead|death|blood\w*|gun\w*|knife|knives|weapon\w*|monster\w*|scary|scared|"
    r"hate|stupid|dumb|shut up|ugly|fat|idiot|poop\w*|scream\w*|nightmare\w*|ghost\w*)\b", re.I)
KIDS_COMMERCIAL = re.compile(
    r"\b(subscribe|click|tap (the|that)|buy|shop|toy store|link in|like and|comment below|"
    r"ask (your|mommy|daddy) to buy|download)\b", re.I)
KIDS_UNSAFE_VISUAL = re.compile(r"\b(flash\w*|strobe\w*|flicker\w*|jump ?scare|explosion\w*)\b", re.I)
# Titles and characters owned by others: never reference or imitate.
KNOWN_IP = re.compile(
    r"\b(wheels on the bus|baby shark|cocomelon|jj\b|peppa|bluey|paw patrol|pinkfong|little baby bum|"
    r"super simple songs|mickey|disney|pok[eé]mon|elmo|sesame street|blippi|ms\.? rachel)\b", re.I)

PSYCH_DIAGNOSIS = re.compile(
    r"\b(you (have|might have|probably have) (adhd|autism|depression|anxiety disorder|bpd|ocd|ptsd|bipolar)|"
    r"diagnos\w*|cure[sd]?\b|treat(s|ment)? (for|your)|prescri\w*|medication|instead of therapy|"
    r"this will fix your)\b", re.I)
CLAIM_SIGNAL = re.compile(r"\b(stud(y|ies)|research(ers)?|experiment|scientists?|percent|per cent|found that|"
                          r"according to|(19|20)\d\d)\b|\d+\s?%", re.I)


def kids_script_qa(sp: dict[str, Any]) -> Report:
    r = Report()
    for s in sp.get("scenes", []):
        sid = s.get("id")
        words = " ".join([display(s.get("narration") or "")] + [display(d.get("text", "")) for d in s.get("dialogue") or []])
        if m := KIDS_BANNED.search(words):
            r.add("error", "kids_unsafe_word", f"not suitable for toddlers: \u201c{m.group(0)}\u201d", sid)
        if m := KIDS_COMMERCIAL.search(words):
            r.add("error", "kids_commercial", f"calls to action or buying are not allowed for kids: \u201c{m.group(0)}\u201d", sid)
        vis = " ".join([s.get("visual") or "", s.get("sound") or ""])
        if m := KIDS_UNSAFE_VISUAL.search(vis):
            r.add("error", "kids_unsafe_visual", f"avoid \u201c{m.group(0)}\u201d (photosensitivity / fear)", sid)
        for sentence in re.split(r"[.!?]+", words):
            n = len(sentence.split())
            if n > 14:
                r.add("error", "kids_sentence_long", f"sentence of {n} words; keep under 10 for toddlers", sid)
            elif n > 10:
                r.add("warning", "kids_sentence_long", f"sentence of {n} words; aim for 10 or fewer", sid)
    allt = json.dumps(sp, ensure_ascii=False)
    if m := KNOWN_IP.search(allt):
        r.add("error", "third_party_ip", f"references another owner's song or character: \u201c{m.group(0)}\u201d")
    chars = {c for s in sp.get("scenes", []) for c in (s.get("characters") or [])}
    unknown = chars - {"Pip", "Momo", "Bea", "Tuck", "Narrator"}
    if unknown:
        r.add("error", "unknown_character", f"not in the character library: {', '.join(sorted(unknown))}")
    if sp.get("format") == "song":
        lines = [l.strip().lower() for l in subtitle_text(sp) if l.strip()]
        if lines and len(set(lines)) / len(lines) > 0.85:
            r.add("warning", "kids_low_repetition", "songs for toddlers work best with a repeated chorus")
    return r


def psych_script_qa(sp: dict[str, Any]) -> Report:
    r = Report()
    for s in sp.get("scenes", []):
        sid = s.get("id")
        text = display(s.get("narration") or "")
        if m := PSYCH_DIAGNOSIS.search(text):
            r.add("error", "medical_claim", f"reads as diagnosis or treatment advice: \u201c{m.group(0)}\u201d", sid)
        if CLAIM_SIGNAL.search(text):
            claims = s.get("claims") or []
            sourced = [c for c in claims if re.match(r"https?://", str(c.get("source", "")))]
            if not sourced:
                r.add("error", "unsourced_claim", "factual claim with no source URL in this scene's claims", sid)
            for c in claims:
                if c.get("strength") not in (None, "established", "supported", "contested", "speculative"):
                    r.add("warning", "claim_strength", f"unknown strength label {c.get('strength')!r}", sid)
                if c.get("strength") in ("contested", "speculative") and not re.search(
                        r"\b(may|might|some|suggest|theor|debate|argue|not sure|unclear|one idea|still)\w*", text, re.I):
                    r.add("error", "overclaim", "claim is marked contested/speculative but the narration states it as fact", sid)
    return r


def script_qa(sp: dict[str, Any], brand: str) -> Report:
    r = validate_screenplay(sp, words_per_second=(1.2, 2.6) if brand == "baby" else (1.6, 3.2))
    r.extend(kids_script_qa(sp) if brand == "baby" else psych_script_qa(sp))
    return r


# ------------------------------------------------------------------ video QA (ffprobe / ffmpeg)
FORMAT_SPEC = {
    # format: (width, height, min_s, max_s)
    "reel": (1080, 1920, 15, 90),
    "short": (1080, 1920, 15, 180),
    "long": (1920, 1080, 240, 1200),
    "song": (1920, 1080, 45, 300),
    "story": (1920, 1080, 120, 600),
    "compilation": (1920, 1080, 600, 3600),
}


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=1800)


def probe(path: str | Path) -> dict[str, Any]:
    out = _run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)])
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or "ffprobe failed")
    return json.loads(out.stdout)


def loudness(path: str | Path) -> dict[str, float]:
    out = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"])
    txt = out.stderr
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", txt)
    p = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", txt)
    return {"integrated_lufs": float(i[-1]) if i else float("nan"),
            "true_peak_dbfs": float(p[-1]) if p else float("nan")}


def black_and_frozen(path: str | Path) -> dict[str, list[tuple[float, float]]]:
    out = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vf",
                "blackdetect=d=0.8:pix_th=0.08,freezedetect=n=0.001:d=2.5", "-an", "-f", "null", "-"])
    blacks = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", out.stderr)]
    starts = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", out.stderr)]
    ends = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", out.stderr)]
    frozen = list(zip(starts, ends + [float("inf")] * (len(starts) - len(ends))))
    return {"black": blacks, "frozen": frozen}


def parse_srt(srt: str) -> list[dict[str, Any]]:
    cues = []
    for block in re.split(r"\n\s*\n", srt.strip()):
        lines = block.strip().splitlines()
        if len(lines) < 2:
            continue
        tl = lines[1] if "-->" in lines[1] else lines[0]
        m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", tl)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        text = " ".join(lines[2:] if "-->" in lines[1] else lines[1:])
        cues.append({"start": start, "end": end, "text": text})
    return cues


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", s.lower())


def subtitle_qa(srt: str, duration: float, expected_text: list[str] | None = None) -> Report:
    r = Report()
    cues = parse_srt(srt)
    if not cues:
        r.add("error", "no_subtitles", "subtitle file is empty or unreadable")
        return r
    prev_end = 0.0
    for i, c in enumerate(cues, 1):
        if c["end"] <= c["start"]:
            r.add("error", "subtitle_timing", f"cue {i} ends before it starts")
        if c["start"] < prev_end - 0.05:
            r.add("error", "subtitle_overlap", f"cue {i} overlaps the previous cue")
        if len(c["text"]) > 84:
            r.add("warning", "subtitle_long", f"cue {i} has {len(c['text'])} characters; keep to 2 short lines")
        prev_end = c["end"]
    if cues[-1]["end"] > duration + 0.5:
        r.add("error", "subtitle_past_end", f"subtitles run to {cues[-1]['end']:.1f}s but video is {duration:.1f}s")
    if expected_text:
        want = _words(" ".join(expected_text))
        got = _words(" ".join(c["text"] for c in cues))
        if want:
            from difflib import SequenceMatcher
            ratio = SequenceMatcher(None, want, got, autojunk=False).ratio()
            if ratio < 0.92:
                r.add("error", "subtitle_mismatch", f"subtitles match the script only {ratio:.0%}")
    return r


def video_qa(path: str | Path, fmt: str, srt: str | None = None, screenplay: dict[str, Any] | None = None) -> tuple[Report, dict[str, Any]]:
    r = Report()
    if not shutil.which("ffprobe"):
        r.add("error", "no_ffprobe", "ffprobe is not installed on this worker")
        return r, {}
    info = probe(path)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"].get("duration", 0))
    facts: dict[str, Any] = {"duration_s": dur}
    if not v:
        r.add("error", "no_video", "file has no video stream")
        return r, facts
    w, h = int(v["width"]), int(v["height"])
    facts.update(width=w, height=h, codec=v.get("codec_name"))
    num, den = (v.get("avg_frame_rate") or "0/1").split("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 0
    facts["fps"] = round(fps, 2)
    spec = FORMAT_SPEC.get(fmt)
    if spec:
        sw, sh, lo, hi = spec
        if (w, h) != (sw, sh):
            lvl = "error" if (w * sh != h * sw) else "warning"
            r.add(lvl, "resolution", f"{w}\u00d7{h}; expected {sw}\u00d7{sh}")
        if not lo <= dur <= hi:
            r.add("error", "duration", f"{dur:.1f}s is outside {lo}\u2013{hi}s for a {fmt}")
    if fps and not 23.9 <= fps <= 60.1:
        r.add("error", "fps", f"{fps:.2f} fps")
    if not a:
        r.add("error", "no_audio", "file has no audio stream")
    else:
        L = loudness(path)
        facts.update(L)
        lufs, peak = L["integrated_lufs"], L["true_peak_dbfs"]
        if lufs != lufs or lufs < -60:
            r.add("error", "silent", "audio is silent")
        elif not -18 <= lufs <= -11:
            r.add("error", "loudness", f"{lufs:.1f} LUFS; target \u221214 \u00b12 (range \u221218 to \u221211)")
        if peak == peak and peak > -0.5:
            r.add("error", "clipping", f"peak {peak:.1f} dBFS; keep below \u22121")
    bf = black_and_frozen(path)
    facts.update(bf)
    for s0, e0 in bf["black"]:
        r.add("error", "black_frames", f"black screen {s0:.1f}\u2013{e0:.1f}s")
    for s0, e0 in bf["frozen"]:
        r.add("warning", "frozen_frames", f"no motion {s0:.1f}\u2013{min(e0, dur):.1f}s")
    if srt is not None:
        r.extend(subtitle_qa(srt, dur, subtitle_text(screenplay) if screenplay else None))
    elif fmt in ("reel", "short", "long"):
        r.add("error", "no_subtitles", "subtitles are required for this format")
    return r, facts
