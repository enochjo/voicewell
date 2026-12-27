import json
import logging
from collections.abc import Callable, Mapping, Sequence

import httpx2

from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HaikuUse

__all__ = ["Anthropic", "form"]

log = logging.getLogger(__name__)

_API = "https://api.anthropic.com/v1/messages"
_API_VERSION = "2023-06-01"
_WAIT_SECONDS = 300
_ASK_AGAIN = frozenset({429, 500, 502, 503, 504, 529})
_TRIES = 4
_FIRST_WAIT_SECONDS = 2.0


def form(**entries: object) -> Mapping[str, object]:
    return {"type": "object", "properties": entries, "required": list(entries), "additionalProperties": False}


class Anthropic:
    def __init__(
        self, api_key: str, clock: Clock, *, model: str, made: Callable[[], httpx2.AsyncBaseTransport]
    ) -> None:
        self._headers = {"x-api-key": api_key, "anthropic-version": _API_VERSION}
        self._clock = clock
        self._made = made
        self.used = HaikuUse(model, 0, 0)

    async def fill_in(
        self, asked_for: Mapping[str, object], *, instructions: str, given: str, most_tokens: int, thinks: bool
    ) -> Mapping[str, object] | None:
        request = {
            "model": self.used.model,
            "max_tokens": most_tokens,
            "thinking": {"type": "adaptive" if thinks else "disabled"},
            "system": instructions,
            "messages": [{"role": "user", "content": given}],
            "output_config": {"format": {"type": "json_schema", "schema": asked_for}},
        }
        for tried in range(1, _TRIES + 1):
            try:
                async with httpx2.AsyncClient(
                    headers=self._headers, timeout=_WAIT_SECONDS, transport=self._made()
                ) as client:
                    response = (await client.post(_API, json=request)).raise_for_status()
            except httpx2.HTTPError as failed:
                log.warning("Haiku gave no answer on try %d: %s", tried, _without_the_key(failed))
                wait = _wait_to_ask_again(failed, tried)
                if wait is None:
                    return None
                await self._clock.sleep(wait)
            else:
                answered: dict[str, object] = response.json()
                usage = answered["usage"]
                assert isinstance(usage, dict), f"Anthropic says {usage} was used"
                self.used = self.used.and_more(usage["input_tokens"], output_tokens=usage["output_tokens"])
                if answered["stop_reason"] == "max_tokens":
                    log.warning("Haiku's answer was cut short at %s tokens", most_tokens)
                    return None
                content = answered["content"]
                assert isinstance(content, list), f"Anthropic answers with a {type(content).__name__}"
                return _filled_in(content)
        raise AssertionError("the last try never asks again")


def _filled_in(content: Sequence[object]) -> Mapping[str, object] | None:
    texts = [str(block["text"]) for block in content if isinstance(block, dict) and block["type"] == "text"]
    try:
        filled_in: dict[str, object] = json.loads("".join(texts))
    except ValueError:
        log.exception("Haiku's answer can't be read")
        return None
    return filled_in


def _without_the_key(failed: httpx2.HTTPError) -> str:
    if isinstance(failed, httpx2.HTTPStatusError):
        return f"status {failed.response.status_code}"
    return type(failed).__name__


def _wait_to_ask_again(failed: httpx2.HTTPError, tried: int) -> float | None:
    if tried == _TRIES:
        return None
    if isinstance(failed, httpx2.HTTPStatusError):
        if failed.response.status_code not in _ASK_AGAIN:
            return None
        named = str(failed.response.headers.get("retry-after", ""))
        if named.isdigit():
            return float(named)
    elif not isinstance(failed, httpx2.TransportError) or isinstance(failed, httpx2.TimeoutException):
        return None
    return _FIRST_WAIT_SECONDS * 2.0 ** (tried - 1)
