import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

import httpx2

from voicewell.shared.anthropic import HaikuFailed, ToFillIn
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HAIKU, HaikuUse
from voicewell.shared.keys import Key
from voicewell.shared.tasks import WentWrong
from voicewell.shared.web import Json, Site
from voicewell.shared.wire import Unread, json_schema, read_answer

log = logging.getLogger(__name__)

_API = "https://api.anthropic.com/v1"
_API_VERSION = "2023-06-01"
_ANSWERS_WITHIN = timedelta(minutes=5)
_ASK_AGAIN = frozenset({429, 500, 502, 503, 504, 529})
_TRIES = 4
_FIRST_WAIT_SECONDS = 2.0


@dataclass(frozen=True)
class _Usage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class _Block:
    type: str
    text: str | None


@dataclass(frozen=True)
class _Answer:
    usage: _Usage
    stop_reason: str
    content: tuple[_Block, ...]


@dataclass(frozen=True)
class _NoAnswer(WentWrong):
    why: str
    ask_again_in_seconds: float | None


class AnthropicAdapter:
    def __init__(self, api_key: Key, clock: Clock, *, made: Callable[[], httpx2.AsyncBaseTransport]) -> None:
        self._anthropic = Site(
            _API, made, {"x-api-key": api_key.in_the_clear, "anthropic-version": _API_VERSION}, _ANSWERS_WITHIN
        )
        self._clock = clock
        self.used = HaikuUse(HAIKU, 0, output_tokens=0)

    async def fill_in[Form](self, asked: ToFillIn[Form]) -> Form:
        request = Json(
            {
                "model": HAIKU,
                "max_tokens": asked.most_tokens,
                "thinking": {"type": "adaptive" if asked.thinks else "disabled"},
                "system": asked.instructions,
                "messages": [{"role": "user", "content": asked.given}],
                "output_config": {"format": {"type": "json_schema", "schema": json_schema(asked.form)}},
            }
        )
        answer = read_answer(await self._insisted(request), _Answer)
        self.used = self.used.and_more(answer.usage.input_tokens, output_tokens=answer.usage.output_tokens)
        if answer.stop_reason == "max_tokens":
            raise HaikuFailed(f"Haiku's answer was cut short at {asked.most_tokens} tokens")
        texts = [block.text for block in answer.content if block.type == "text" and block.text is not None]
        return read_answer("".join(texts), asked.form)

    async def _insisted(self, request: Json) -> Unread:
        for tried in range(1, _TRIES + 1):
            answer = await self._asked(request, tried)
            if isinstance(answer, Unread):
                return answer
            log.warning("Haiku gave no answer on try %d: %s", tried, answer.why)
            if answer.ask_again_in_seconds is None:
                raise HaikuFailed(f"Haiku gave no answer: {answer.why}")
            await self._clock.sleep(timedelta(seconds=answer.ask_again_in_seconds))
        raise AssertionError("the last try never asks again")

    async def _asked(self, request: Json, tried: int) -> Unread | _NoAnswer:
        try:
            return await self._anthropic.post("/messages", request)
        except httpx2.HTTPError as failed:
            return _NoAnswer(_without_the_key(failed), _wait_to_ask_again(failed, tried))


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
        named = failed.response.headers.get("retry-after")
        if named is not None and named.isdigit():
            return float(named)
    elif not isinstance(failed, httpx2.TransportError) or isinstance(failed, httpx2.TimeoutException):
        return None
    return _FIRST_WAIT_SECONDS * 2.0 ** (tried - 1)
