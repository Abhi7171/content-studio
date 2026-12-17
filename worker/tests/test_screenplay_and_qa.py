import subprocess

import pytest

from studio.qa import kids_script_qa, psych_script_qa, script_qa, subtitle_qa, video_qa
from studio.screenplay import (display, narration_for_tts, parse_text_screenplay, spoken, validate_narration,
                               validate_screenplay)

USER_EXAMPLE = """SCENE 1 – VISUAL DIRECTION:
A character is sitting alone in a room, looking at a phone.

NARRATION:
"Have you ever wondered why you keep checking your phone even when you have no notifications?"

SOUND: soft room tone, one phone buzz
"""


def test_user_example_narrator_reads_only_narration():
    sp = parse_text_screenplay(USER_EXAMPLE)
    s = sp["scenes"][0]
    assert s["visual"] == "A character is sitting alone in a room, looking at a phone."
    assert s["sound"] == "soft room tone, one phone buzz"
    tts = narration_for_tts(sp)
    assert tts == "Have you ever wondered why you keep checking your phone even when you have no notifications?"
    for leaked in ("SCENE", "VISUAL", "NARRATION", "SOUND", "room tone", "sitting alone"):
        assert leaked not in tts
    assert validate_screenplay(sp).passed


@pytest.mark.parametrize("bad", [
    "Scene 2. Now the phone lights up.",
    "VISUAL DIRECTION: the phone lights up.",
    "NARRATION: Have you ever wondered?",
    "Have you ever wondered? [phone buzzes]",
    "Have you ever wondered? (beat) Exactly.",
    "CUT TO the kitchen. You forgot why you came in.",
    "Close-up on the phone as you reach for it.",
    "Pip: Hello friends!",
    "**Why** do we do this?",
    "Read more at https://example.com",
])
def test_production_notes_never_reach_the_voice(bad):
    assert not validate_narration(bad).passed


def test_spoken_forms():
    t = "In a {2016|twenty sixteen} study, stress peaked at {50%|fifty percent}."
    assert spoken(t) == "In a twenty sixteen study, stress peaked at fifty percent."
    assert display(t) == "In a 2016 study, stress peaked at 50%."
    r = validate_narration(t)
    assert r.passed and not r.issues
    assert any(i.code == "raw_number" for i in validate_narration("Stress peaked at 50%.").issues)


def test_pacing_and_repeated_scenes():
    sp = {"target_seconds": 5, "scenes": [
        {"id": "a", "visual": "a loop", "narration": " ".join(["word"] * 30)},
        {"id": "b", "visual": "A loop.", "narration": "Hi."}]}
    codes = {i.code for i in validate_screenplay(sp).issues}
    assert {"too_fast", "repeated_scene"} <= codes


def test_psychology_claims_need_sources_and_honesty():
    sp = {"scenes": [{"id": "s", "visual": "chart", "narration": "A {2016|twenty sixteen} study found stress peaks."}]}
    assert any(i.code == "unsourced_claim" for i in psych_script_qa(sp).issues)
    sp["scenes"][0]["claims"] = [{"text": "x", "source": "https://pubmed.ncbi.nlm.nih.gov/27020312/",
                                  "strength": "established"}]
    assert psych_script_qa(sp).passed
    sp["scenes"][0]["claims"][0]["strength"] = "speculative"
    assert any(i.code == "overclaim" for i in psych_script_qa(sp).issues)
    sp2 = {"scenes": [{"id": "s", "visual": "v", "narration": "If you do this, you probably have ADHD."}]}
    assert any(i.code == "medical_claim" for i in psych_script_qa(sp2).issues)


def test_kids_safety_and_originality():
    ok = {"format": "song", "scenes": [
        {"id": "a", "visual": "Pip waves in a sunny garden", "narration": "Hello, hello, Pip says hello!",
         "characters": ["Pip"]},
        {"id": "b", "visual": "Momo claps", "narration": "Hello, hello, Pip says hello!", "characters": ["Momo"]}]}
    assert kids_script_qa(ok).passed
    bad = {"format": "song", "scenes": [
        {"id": "a", "visual": "Pip with flashing lights", "narration": "Subscribe now! The scary monster is here.",
         "characters": ["Pip", "Peppa"]}]}
    codes = {i.code for i in kids_script_qa(bad).issues}
    assert {"kids_unsafe_word", "kids_commercial", "kids_unsafe_visual", "third_party_ip", "unknown_character"} <= codes
    assert not script_qa(bad, "baby").passed


def test_subtitle_checks():
    srt = "1\n00:00:00,000 --> 00:00:02,000\nHello there.\n\n2\n00:00:01,500 --> 00:00:09,000\nGeneral.\n"
    codes = {i.code for i in subtitle_qa(srt, 5.0, ["Hello there.", "General Kenobi."]).issues}
    assert {"subtitle_overlap", "subtitle_past_end", "subtitle_mismatch"} <= codes


def _make(path, size="1080x1920", dur=20, audio=True, volume=0.2):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=30:duration={dur}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}", "-af", f"volume={volume}"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-shortest", str(path)]
    subprocess.run(cmd, check=True)


def test_video_qa_catches_wrong_format_and_missing_audio(tmp_path):
    p = tmp_path / "landscape.mp4"
    _make(p, size="1920x1080", dur=16, audio=False)
    rep, facts = video_qa(p, "reel", srt=None)
    codes = {i.code for i in rep.issues}
    assert {"resolution", "no_audio", "no_subtitles"} <= codes
    assert facts["width"] == 1920


def test_video_qa_loudness(tmp_path):
    p = tmp_path / "quiet.mp4"
    _make(p, dur=16, volume=0.03)
    rep, facts = video_qa(p, "reel", srt="1\n00:00:00,000 --> 00:00:02,000\nhi\n")
    assert any(i.code == "loudness" for i in rep.issues)
