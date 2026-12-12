"""Anthropic's Messages API, as the Claude adapters ask it: each whole answer and what it cost."""

from dataclasses import dataclass
from typing import Any

import httpx2

API = "https://api.anthropic.com/v1/messages"
# The Messages API version spoken, sent with every request.
API_VERSION = "2023-06-01"
# The model that translates live, the one scripts/check-accounts checks the key reaches.
HAIKU = "claude-haiku-5-5"
# The model that makes and judges the Bench's yardsticks, the latest Opus, which scripts/check-accounts checks too.
OPUS = "claude-opus-5-5"
# Each model's price in US cents per token, read and written (docs/research/scoring-translation-against-opus.md).
_PRICES = {HAIKU: (0.10e-4, 0.50e-4), OPUS: (4e-4, 20e-4)}
# How long Anthropic is given to answer, in seconds: long enough to write the longest answer; Bubbles gives up on a
# slow live answer well before this. Guessed.
WAIT_SECONDS = 300


@dataclass(frozen=True)
class Answered:
    """Anthropic's whole answer: its `content` blocks, as the API gives them, and what it cost, in US `cents`."""

    content: list[dict[str, Any]]
    cents: float


class Anthropic:
    """Asks with the account's Anthropic key, which goes to Anthropic and nowhere else."""

    def __init__(self, api_key: str) -> None:
        self._headers = {"x-api-key": api_key, "anthropic-version": API_VERSION}

    async def asked(self, request: dict[str, object]) -> Answered | None:
        """Anthropic's whole answer to `request`, which asks the live translator's model or the Bench's; None when it
        errs, times out or is cut off."""
        try:
            async with httpx2.AsyncClient(headers=self._headers, timeout=WAIT_SECONDS) as client:
                response = (await client.post(API, json=request)).raise_for_status()
        # An error or a timeout is no answer. Nothing is logged, so nothing about the request, its key among it,
        # reaches an App log entry.
        except httpx2.HTTPError:
            return None
        answered: dict[str, Any] = response.json()
        if answered["stop_reason"] == "max_tokens":
            return None
        read, written = _PRICES[str(request["model"])]
        usage = answered["usage"]
        return Answered(answered["content"], float(usage["input_tokens"] * read + usage["output_tokens"] * written))
