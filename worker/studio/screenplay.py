"""Screenplays: parsing, the spoken/display split, and the narration validator.

The narrator must only ever read narration. Everything else in a screenplay
(scene headings, visual direction, sound notes, character labels) is kept in
separate fields, and every narration string is validated before voice-over.

Spoken forms: write ``{2016|twenty sixteen}`` to show "2016" in subtitles and
have the voice say "twenty sixteen" (same convention as ReelFactory).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

SPOKEN_FORM = re.compile(r"\{([^{}|]+)\|([^{}|]+)\}")

# Labels that must never be read aloud.
FIELD_LABELS = {
    "VISUAL DIRECTION": "visual", "VISUAL": "visual", "VISUALS": "visual",
    "ANIMATION": "visual", "ANIMATION INSTRUCTIONS": "visual",
    "NARRATION": "narration", "VOICE": "narration", "VO": "narration",
    "DIALOGUE": "dialogue", "LYRICS": "dialogue",
    "ON-SCREEN TEXT": "on_screen_text", "ON SCREEN TEXT": "on_screen_text", "TEXT": "on_screen_text",
    "SOUND": "sound", "SFX": "sound", "MUSIC": "sound", "SOUND DESIGN": "sound",
    "CHARACTERS": "characters", "NOTES": "notes", "PRODUCTION NOTES": "notes",
}
SCENE_HEADING = re.compile(r"^\s*SCENE\s+(\d+)\s*(?:[-\u2013\u2014:]\s*(.*))?$", re.I)
LABEL_LINE = re.compile(r"^\s*([A-Z][A-Z \-/]{1,30}?)\s*(?:[-\u2013\u2014]\s*([A-Z][A-Z \-/]{1,30}))?\s*:\s*(.*)$")


@dataclass
class Issue:
    level: str          # "error" | "warning"
    code: str
    message: str
    scene: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"level": self.level, "code": self.code, "message": self.message, "scene": self.scene}


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not any(i.level == "error" for i in self.issues)

    def add(self, level: str, code: str, message: str, scene: str | None = None) -> None:
        self.issues.append(Issue(level, code, message, scene))

    def extend(self, other: "Report") -> "Report":
        self.issues.extend(other.issues)
        return self

    def as_dict(self) -> dict[str, Any]:
        return {"passed": self.passed, "issues": [i.as_dict() for i in self.issues]}


# ------------------------------------------------------------------ parsing
def parse_text_screenplay(text: str, title: str = "") -> dict[str, Any]:
    """Parse the plain-text format:

        SCENE 1 – VISUAL DIRECTION:
        A character is sitting alone in a room, looking at a phone.

        NARRATION:
        "Have you ever wondered why ...?"

    Text under a label belongs to that field until the next label or scene.
    """
    scenes: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    fld: str | None = None

    def new_scene(n: str, name: str = "") -> dict[str, Any]:
        s = {"id": f"scene-{n}", "n": int(n), "name": name.strip(), "visual": "", "narration": "",
             "dialogue": [], "on_screen_text": "", "sound": "", "characters": [], "notes": ""}
        scenes.append(s)
        return s

    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        m = SCENE_HEADING.match(line)
        if m:
            rest = (m.group(2) or "").strip()
            cur = new_scene(m.group(1))
            fld = None
            # "SCENE 1 – VISUAL DIRECTION: text"
            lm = re.match(r"^([A-Z][A-Z \-/]+?)\s*:\s*(.*)$", rest)
            if lm and lm.group(1).strip().upper() in FIELD_LABELS:
                fld = FIELD_LABELS[lm.group(1).strip().upper()]
                _append(cur, fld, lm.group(2))
            elif rest:
                cur["name"] = rest.rstrip(":")
            continue
        lm = LABEL_LINE.match(line)
        if lm:
            label = (lm.group(2) or lm.group(1)).strip().upper()
            if label in FIELD_LABELS:
                if cur is None:
                    cur = new_scene(str(len(scenes) + 1))
                fld = FIELD_LABELS[label]
                _append(cur, fld, lm.group(3))
                continue
        if cur is None:
            cur = new_scene(str(len(scenes) + 1))
        if fld is None:
            fld = "notes"
        _append(cur, fld, line)

    for s in scenes:
        s["narration"] = _strip_quotes(s["narration"].strip())
        for k in ("visual", "on_screen_text", "sound", "notes"):
            s[k] = s[k].strip()
        if isinstance(s["characters"], str):
            s["characters"] = [c.strip() for c in s["characters"].split(",") if c.strip()]
    return {"title": title, "scenes": scenes}


def _append(scene: dict[str, Any], fld: str, text: str) -> None:
    text = text.strip()
    if not text:
        return
    if fld == "dialogue":
        m = re.match(r"^([A-Za-z][\w ]{0,20}):\s*(.+)$", text)
        if m:
            scene["dialogue"].append({"character": m.group(1).strip(), "text": _strip_quotes(m.group(2))})
        else:
            scene["dialogue"].append({"character": "Narrator", "text": _strip_quotes(text)})
        return
    if fld == "characters":
        prev = scene["characters"] if isinstance(scene["characters"], str) else ", ".join(scene["characters"])
        scene["characters"] = (prev + ", " + text).strip(", ")
        return
    scene[fld] = (scene[fld] + " " + text).strip()


def _strip_quotes(s: str) -> str:
    s = s.strip()
    pairs = [('"', '"'), ("\u201c", "\u201d"), ("'", "'"), ("\u2018", "\u2019")]
    for a, b in pairs:
        if len(s) >= 2 and s.startswith(a) and s.endswith(b):
            return s[1:-1].strip()
    return s


# ------------------------------------------------------------------ spoken / display
def spoken(text: str) -> str:
    """What the voice reads."""
    return SPOKEN_FORM.sub(lambda m: m.group(2), text)


def display(text: str) -> str:
    """What subtitles show."""
    return SPOKEN_FORM.sub(lambda m: m.group(1), text)


def voice_lines(screenplay: dict[str, Any]) -> list[dict[str, str]]:
    """Ordered list of {scene, character, text} for TTS: narration and dialogue only."""
    out: list[dict[str, str]] = []
    for s in screenplay.get("scenes", []):
        if s.get("narration"):
            out.append({"scene": s.get("id", ""), "character": s.get("voice", "Narrator"),
                        "text": spoken(s["narration"])})
        for d in s.get("dialogue", []) or []:
            out.append({"scene": s.get("id", ""), "character": d.get("character", "Narrator"),
                        "text": spoken(d["text"])})
    return out


def narration_for_tts(screenplay: dict[str, Any]) -> str:
    return "\n\n".join(v["text"] for v in voice_lines(screenplay))


def subtitle_text(screenplay: dict[str, Any]) -> list[str]:
    out = []
    for s in screenplay.get("scenes", []):
        if s.get("narration"):
            out.append(display(s["narration"]))
        for d in s.get("dialogue", []) or []:
            out.append(display(d["text"]))
    return out


# ------------------------------------------------------------------ validation
_LEAK_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("scene_heading", re.compile(r"\bscene\s*\d+\b", re.I), "scene number in narration"),
    ("field_label", re.compile(
        r"\b(VISUAL DIRECTION|VISUALS?|NARRATION|NARRATOR|ON[- ]SCREEN TEXT|SFX|SOUND DESIGN|ANIMATION|"
        r"PRODUCTION NOTES?|DIALOGUE|LYRICS)\s*:", re.I), "production label in narration"),
    ("screenplay_term", re.compile(r"\b(CUT TO|FADE (IN|OUT)|DISSOLVE TO|INT\.|EXT\.|V\.O\.|O\.S\.|B-ROLL)\b"),
     "screenplay term in narration"),
    ("camera_direction", re.compile(
        r"\b(close[- ]up|wide shot|camera (pans|zooms|moves|cuts)|pan (to|across)|zoom (in|out) (on|to)|"
        r"cutaway|b-roll|lower third|transition to|smash cut)\b", re.I), "camera or edit direction in narration"),
    ("caps_label", re.compile(r"(^|\n)\s*[A-Z][A-Z\- ]{2,24}:\s"), "ALL-CAPS label in narration"),
    ("character_label", re.compile(r"(^|\n|\.\s)\s*(Pip|Momo|Bea|Tuck|Narrator|Host)\s*:", re.I),
     "character label in narration"),
    ("bracket_note", re.compile(r"\[[^\]]*\]|\((beat|pause|laughs?|music|sfx|whisper\w*|v\.o\.|on screen)[^)]*\)", re.I),
     "bracketed stage note in narration"),
    ("markdown", re.compile(r"(\*\*|__|^#{1,6}\s|`|^\s*[-*]\s|\|)", re.M), "markdown or list syntax in narration"),
    ("url", re.compile(r"https?://|www\.", re.I), "URL in narration"),
    ("emoji", re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]"), "emoji in narration"),
]


def validate_narration(text: str, scene: str | None = None) -> Report:
    r = Report()
    if not text or not text.strip():
        return r
    check = spoken(text) + "\n" + display(text)
    for code, pat, msg in _LEAK_PATTERNS:
        m = pat.search(check)
        if m:
            r.add("error", code, f"{msg}: \u201c{m.group(0).strip()}\u201d", scene)
    # stray braces after spoken-form substitution
    rest = SPOKEN_FORM.sub("", text)
    if "{" in rest or "}" in rest:
        r.add("error", "bad_spoken_form", "unbalanced { } — use {display|spoken}", scene)
    # numbers the voice may misread
    for m in re.finditer(r"\d[\d,.:%]*", SPOKEN_FORM.sub("", text)):
        r.add("warning", "raw_number", f"\u201c{m.group(0)}\u201d has no spoken form; write {{{m.group(0)}|…}}", scene)
    return r


def validate_screenplay(sp: dict[str, Any], words_per_second: tuple[float, float] = (1.6, 3.2)) -> Report:
    r = Report()
    scenes = sp.get("scenes") or []
    if not scenes:
        r.add("error", "no_scenes", "screenplay has no scenes")
        return r
    ids = [s.get("id") for s in scenes]
    if len(ids) != len(set(ids)):
        r.add("error", "duplicate_scene_id", "two scenes share an id")
    seen_visuals: dict[str, str] = {}
    for s in scenes:
        sid = s.get("id")
        if not (s.get("visual") or "").strip():
            r.add("error", "missing_visual", "scene has no visual direction", sid)
        if not (s.get("narration") or "").strip() and not s.get("dialogue") and not s.get("music_only"):
            r.add("warning", "silent_scene", "scene has no narration or dialogue", sid)
        r.extend(validate_narration(s.get("narration") or "", sid))
        for d in s.get("dialogue") or []:
            r.extend(validate_narration(d.get("text") or "", sid))
        v = re.sub(r"\W+", " ", (s.get("visual") or "").lower()).strip()
        if v and v in seen_visuals:
            r.add("error", "repeated_scene", f"same visual as {seen_visuals[v]}", sid)
        elif v:
            seen_visuals[v] = sid
        # narration accidentally pasted into visual or vice versa
        if (s.get("narration") or "").strip() and (s.get("narration") or "").strip() == (s.get("visual") or "").strip():
            r.add("error", "narration_equals_visual", "narration and visual are identical", sid)

    # whole-text re-check: what will actually be sent to TTS
    tts = narration_for_tts(sp)
    for i in validate_narration(tts).issues:
        if i.level == "error" and not any(j.code == i.code for j in r.issues):
            r.add("error", i.code, "final TTS text: " + i.message)

    target = sp.get("target_seconds")
    if target:
        words = len(re.findall(r"[\w']+", tts))
        wps = words / float(target)
        lo, hi = words_per_second
        if wps > hi:
            r.add("error", "too_fast", f"{words} words for {target}s = {wps:.1f} words/s (max {hi})")
        elif wps < lo:
            r.add("warning", "too_slow", f"{words} words for {target}s = {wps:.1f} words/s (min {lo})")
    return r
