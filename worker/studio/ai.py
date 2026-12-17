"""Claude API calls with cost logging and a hard monthly budget stop."""
from __future__ import annotations

import os
from typing import Any, Callable

from .costs import BudgetExceeded, claude_cost

BRAND_GUIDES = {
    "psychology": """Brand: Why We Do. Premium, minimal 2D vector explainers about psychology, behaviour and how things work.
Voice: calm, curious, warm; plain words; short sentences. One clear idea per scene. Strong hook in the first line.
Accuracy: every factual claim names its study or source with a URL in that scene's claims, and is labelled
established / supported / contested / speculative. Contested or speculative claims must be worded as such.
Never diagnose, never give medical, financial or legal advice. No clickbait that the video does not deliver.
Visual style: paper ground #FEFFFD, ink #101410, accent #2F6BFF; hairline rules; one drawn metaphor per scene;
no more than 6 words of on-screen text per scene.""",
    "baby": """Brand: Pebble Patch. Gentle songs and stories for babies, toddlers and preschoolers (made for kids).
Characters (the only ones allowed): Pip (butter-yellow chick, curious, alphabet), Momo (sky-blue baby elephant,
gentle, counting), Bea (peach bunny, one floppy ear, colours and shapes), Tuck (mint turtle with lilac shell,
sleepy, bedtime and manners). Short sentences (under 10 words), lots of repetition, a repeated chorus in songs.
Everything original; public-domain traditional rhymes only with a new arrangement. Never reference other
channels, brands or characters. No scary, violent or commercial content, no calls to subscribe or buy, no
flashing visuals. Soft pastel palette, rounded shapes, slow easing.""",
}

SCREENPLAY_TOOL = {
    "name": "submit_screenplay",
    "description": "Submit the finished screenplay. Narration fields contain ONLY words to be spoken.",
    "input_schema": {
        "type": "object",
        "required": ["title", "hook", "target_seconds", "scenes", "youtube_title", "description", "tags"],
        "properties": {
            "title": {"type": "string"},
            "hook": {"type": "string", "description": "the first spoken line"},
            "target_seconds": {"type": "integer"},
            "youtube_title": {"type": "string", "maxLength": 90},
            "description": {"type": "string"},
            "tags": {"type": "array", "items": {"type": "string"}, "maxItems": 15},
            "thumbnail": {"type": "object", "properties": {
                "words": {"type": "string", "description": "3 words or fewer"},
                "image": {"type": "string", "description": "the single drawn object or character pose"}}},
            "scenes": {"type": "array", "minItems": 3, "items": {
                "type": "object",
                "required": ["id", "visual", "narration"],
                "properties": {
                    "id": {"type": "string", "description": "short slug, e.g. hook"},
                    "visual": {"type": "string", "description": "what is drawn and how it moves; never spoken"},
                    "narration": {"type": "string", "description": "ONLY the spoken words. No labels, scene numbers, "
                                  "brackets or directions. Write numbers as {display|spoken}, e.g. {50%|fifty percent}."},
                    "dialogue": {"type": "array", "items": {"type": "object", "properties": {
                        "character": {"type": "string"}, "text": {"type": "string"}}}},
                    "on_screen_text": {"type": "string"},
                    "sound": {"type": "string", "description": "music and sound effects; never spoken"},
                    "characters": {"type": "array", "items": {"type": "string"}},
                    "claims": {"type": "array", "items": {"type": "object", "properties": {
                        "text": {"type": "string"}, "source": {"type": "string"},
                        "strength": {"type": "string", "enum": ["established", "supported", "contested", "speculative"]}}}},
                }}},
        },
    },
}


class Claude:
    def __init__(self, owner: str, budget_left: Callable[[], float], log: Callable[..., None],
                 usd_inr: float = 90.0, client: Any = None):
        self.owner = owner
        self.budget_left = budget_left
        self.log = log
        self.usd_inr = usd_inr
        if client is None:
            import anthropic
            client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self.client = client

    def _guard(self, est_usd: float) -> None:
        left = self.budget_left()
        if left - est_usd * self.usd_inr < 0:
            raise BudgetExceeded(f"monthly budget reached (\u20b9{left:.0f} left); raise it in Settings to continue")

    def call(self, *, job_id: int | None, model: str, system: str, messages: list[dict[str, Any]],
             max_tokens: int = 8000, tools: list[dict[str, Any]] | None = None,
             tool_choice: dict[str, Any] | None = None, est_usd: float = 0.25) -> Any:
        self._guard(est_usd)
        kw: dict[str, Any] = dict(model=model, system=system, messages=messages, max_tokens=max_tokens)
        if tools:
            kw["tools"] = tools
        if tool_choice:
            kw["tool_choice"] = tool_choice
        resp = self.client.messages.create(**kw)
        u = resp.usage
        searches = getattr(getattr(u, "server_tool_use", None), "web_search_requests", 0) or 0
        usd = claude_cost(model, u.input_tokens, u.output_tokens,
                          getattr(u, "cache_read_input_tokens", 0) or 0, searches)
        self.log(provider="anthropic", model=model, usd=usd, job_id=job_id,
                 input_tokens=u.input_tokens, output_tokens=u.output_tokens)
        return resp

    # ---------------------------------------------------------------- tasks
    def research(self, *, job_id: int, model: str, brand: str, title: str, angle: str, evidence: str) -> str:
        resp = self.call(
            job_id=job_id, model=model, est_usd=0.4,
            system=BRAND_GUIDES[brand] + "\nYou are the research lead. Find and read the primary sources. "
                   "Report findings with exact citations (authors, year, journal, URL), effect sizes where known, "
                   "and what later replications found. Separate established findings from theories.",
            messages=[{"role": "user", "content": f"Topic: {title}\nAngle: {angle}\nEvidence to verify: {evidence}"}],
            tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": 6}],
            max_tokens=6000)
        return "\n".join(b.text for b in resp.content if getattr(b, "type", "") == "text")

    def screenplay(self, *, job_id: int, model: str, brand: str, fmt: str, title: str, research: str,
                   revise_note: str | None = None, previous: dict[str, Any] | None = None) -> dict[str, Any]:
        length = {"reel": 50, "short": 45, "long": 480, "song": 120, "story": 300, "compilation": 1200}[fmt]
        ask = (f"Write a {fmt} screenplay (about {length} seconds) titled \u201c{title}\u201d.\n"
               f"Research notes:\n{research}\n")
        if previous:
            ask += f"\nRevise this previous version:\n{previous}\nRequested changes: {revise_note}\n"
        resp = self.call(
            job_id=job_id, model=model, est_usd=0.3,
            system=BRAND_GUIDES[brand] + "\nYou are the scriptwriter and screenplay director. Narration holds "
                   "only spoken words; everything visual or audio goes in its own field.",
            messages=[{"role": "user", "content": ask}],
            tools=[SCREENPLAY_TOOL], tool_choice={"type": "tool", "name": "submit_screenplay"}, max_tokens=12000)
        block = next(b for b in resp.content if getattr(b, "type", "") == "tool_use")
        sp = dict(block.input)
        sp["format"] = fmt
        sp["brand"] = brand
        return sp

    def review(self, *, job_id: int, model: str, brand: str, screenplay: dict[str, Any]) -> dict[str, Any]:
        """Independent second read by a different (cheaper) model: factual and tone review."""
        resp = self.call(
            job_id=job_id, model=model, est_usd=0.05,
            system=BRAND_GUIDES[brand] + "\nYou are a strict fact-checker and standards editor. Reply with JSON "
                   '{"verdict":"pass"|"fail","problems":[{"scene":"id","problem":"..."}]}. Fail on any claim the '
                   "cited source does not support, any overclaim, anything unsafe for the audience, or narration "
                   "that contains production notes.",
            messages=[{"role": "user", "content": str(screenplay)}], max_tokens=2000)
        import json, re
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        m = re.search(r"\{.*\}", text, re.S)
        return json.loads(m.group(0)) if m else {"verdict": "fail", "problems": [{"problem": "unreadable review"}]}
