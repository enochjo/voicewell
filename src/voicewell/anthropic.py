"""Anthropic's Messages API, as the live translator asks it: its model's whole answer and what it cost."""

from dataclasses import dataclass
from typing import Any

import httpx2

from voicewell.clock import Clock

API = "https://api.anthropic.com/v1/messages"
# The Messages API version spoken, sent with every request.
API_VERSION = "2023-06-01"
# The model that translates live, the only one asked with the key, which scripts/check-accounts checks it reaches.
_HAIKU = "claude-haiku-5-5"
# Haiku's price in US cents per token, read and written (docs/research/scoring-translation-against-opus.md).
_READ, _WRITTEN = 0.10e-4, 0.50e-4
# How long Anthropic is given to answer, in seconds: long enough to write the longest answer; Bubbles gives up on a
# slow live answer well before this. Guessed.
WAIT_SECONDS = 300
# Answers meaning Anthropic is busy or briefly down, not that the request is wrong: too many requests, a server error,
# overloaded. With 100 asks at once on the Benchmark, about 0.7% of asks got no reply when none was asked again (#843).
_ASK_AGAIN = frozenset({429, 500, 502, 503, 504, 529})
# How many times an ask is sent at most, and the wait before asking again when Anthropic names none, doubled each
# time, in seconds. Guessed.
_TRIES = 4
_FIRST_WAIT_SECONDS = 2.0


@dataclass(frozen=True)
class Answered:
    """Anthropic's whole answer: its `content` blocks, as the API gives them, and what it cost, in US `cents`."""

    content: list[dict[str, Any]]
    cents: float


def as_sent(request: dict[str, object]) -> dict[str, object]:
    """`request`, a Messages API request but for its model, whole as it is sent: with the live translator's model."""
    return request | {"model": _HAIKU}


class Anthropic:
    """Asks only the live translator's model, with the account's Anthropic key, which goes to Anthropic and nowhere
    else, asking again a few times, waiting on `clock`, while Anthropic is busy or can't be reached. A test hands in
    `transport`, standing in for Anthropic's servers."""

    def __init__(self, api_key: str, clock: Clock, *, transport: httpx2.AsyncBaseTransport | None = None) -> None:
        self._headers = {"x-api-key": api_key, "anthropic-version": API_VERSION}
        self._clock = clock
        self._transport = transport

    async def asked(self, request: dict[str, object]) -> Answered | None:
        """The live translator's model's whole answer to `request`, a Messages API request but for its model; None when
        it errs, times out or is cut off, or Anthropic stays busy."""
        for tried in range(1, _TRIES + 1):
            try:
                async with httpx2.AsyncClient(
                    headers=self._headers, timeout=WAIT_SECONDS, transport=self._transport
                ) as client:
                    response = (await client.post(API, json=as_sent(request))).raise_for_status()
            # An error or a timeout is no answer, unless Anthropic was only busy. Nothing is logged, so nothing about
            # the request, its key among it, reaches an App log entry.
            except httpx2.HTTPError as failed:
                wait = _wait_to_ask_again(failed, tried)
                if wait is None:
                    return None
                await self._clock.sleep(wait)
            else:
                answered: dict[str, Any] = response.json()
                if answered["stop_reason"] == "max_tokens":
                    return None
                usage = answered["usage"]
                read, written = usage["input_tokens"] * _READ, usage["output_tokens"] * _WRITTEN
                return Answered(answered["content"], float(read + written))
        raise AssertionError("the last try never asks again")


def _wait_to_ask_again(failed: httpx2.HTTPError, tried: int) -> float | None:
    """Seconds to wait before asking again after `failed`, the `tried`th try; None when it isn't worth asking again."""
    if tried == _TRIES:
        return None
    if isinstance(failed, httpx2.HTTPStatusError):
        if failed.response.status_code not in _ASK_AGAIN:
            return None
        named = str(failed.response.headers.get("retry-after", ""))
        if named.isdigit():
            return float(named)
    # A request that timed out took its whole wait already; one that couldn't be sent, as when a connection drops, is
    # sent again.
    elif not isinstance(failed, httpx2.TransportError) or isinstance(failed, httpx2.TimeoutException):
        return None
    return _FIRST_WAIT_SECONDS * 2.0 ** (tried - 1)
