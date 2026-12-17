"""API price table (USD per million tokens), checked 17 Dec 2026 at
https://platform.claude.com/docs/en/about-claude/pricing . Update here if prices change."""
from __future__ import annotations

CLAUDE_PRICES = {
    # model: (input, output, cache_read)
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),   # prompts up to 100k tokens
}
WEB_SEARCH_USD = 10.0 / 1000  # per search


class BudgetExceeded(RuntimeError):
    pass


def claude_cost(model: str, input_tokens: int, output_tokens: int, cache_read: int = 0,
                web_searches: int = 0, batch: bool = False) -> float:
    if model not in CLAUDE_PRICES:
        raise KeyError(f"no price for {model}; add it to CLAUDE_PRICES")
    pin, pout, pcache = CLAUDE_PRICES[model]
    usd = (input_tokens * pin + output_tokens * pout + cache_read * pcache) / 1_000_000
    if batch:
        usd /= 2
    return usd + web_searches * WEB_SEARCH_USD


def tts_cost(characters: int, usd_per_1k_chars: float) -> float:
    return characters / 1000 * usd_per_1k_chars
