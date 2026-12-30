import logging
from collections.abc import Callable, Mapping
from typing import Protocol

import httpx2

from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.translator import Haiku, OpenAiCompatible, ToFillIn, Translator
from voicewell.shared.translator.anthropic import AnthropicServer
from voicewell.shared.translator.open_ai import OpenAiServer
from voicewell.shared.wire import read_others

__all__ = ["translator_of"]

log = logging.getLogger(__name__)

_ASK_AGAIN = frozenset({429, 500, 502, 503, 504, 529})
_NOT_UNDERSTOOD = frozenset({400, 422})
_TRIES = 4
_FIRST_WAIT_SECONDS = 2.0
_REFUSAL_LETTERS_LOGGED = 300


def translator_of(
    choice: Haiku | OpenAiCompatible, clock: Clock, *, made: Callable[[], httpx2.AsyncBaseTransport]
) -> Translator:
    match choice:
        case Haiku(anthropic_api_key):
            return _TranslatorOverTheWeb(AnthropicServer(anthropic_api_key), clock, made=made)
        case OpenAiCompatible():
            return _TranslatorOverTheWeb(OpenAiServer(choice), clock, made=made)


class _Server(Protocol):
    @property
    def model(self) -> str: ...

    @property
    def address(self) -> str: ...

    @property
    def headers(self) -> Mapping[str, str]: ...

    @property
    def wait_seconds(self) -> float: ...

    @property
    def haiku_used(self) -> HaikuUse: ...

    def request(self, asked: ToFillIn[object]) -> Mapping[str, object]: ...

    def refused(self, why: str) -> None: ...

    def answer(self, response: str) -> str | None: ...


class _TranslatorOverTheWeb:
    def __init__(self, server: _Server, clock: Clock, *, made: Callable[[], httpx2.AsyncBaseTransport]) -> None:
        self._server = server
        self._clock = clock
        self._made = made

    @property
    def haiku_used(self) -> HaikuUse:
        return self._server.haiku_used

    async def fill_in[Form](self, asked: ToFillIn[Form]) -> Form | None:
        server, tried = self._server, 1
        request = server.request(asked)
        while True:
            try:
                async with httpx2.AsyncClient(
                    headers=dict(server.headers), timeout=server.wait_seconds, transport=self._made()
                ) as client:
                    response = (await client.post(server.address, json=request)).raise_for_status()
            except httpx2.HTTPError as failed:
                log.warning("%s gave no answer on try %d: %s", server.model, tried, _without_the_key(failed))
                if isinstance(failed, httpx2.HTTPStatusError) and failed.response.status_code in _NOT_UNDERSTOOD:
                    server.refused(failed.response.text)
                    if (simpler := server.request(asked)) != request:
                        request = simpler
                        continue
                wait = _wait_to_ask_again(failed, tried)
                if wait is None:
                    return None
                await self._clock.sleep(wait)
                tried += 1
            else:
                answer = server.answer(response.text)
                if answer is None:
                    log.warning("%s's answer was cut short at %s tokens", server.model, asked.most_tokens)
                    return None
                return self._read(asked.form, answer)

    def _read[Form](self, form: type[Form], answer: str) -> Form | None:
        try:
            return read_others(answer, form)
        except ValueError:
            log.exception("%s's answer can't be read", self._server.model)
            return None


def _without_the_key(failed: httpx2.HTTPError) -> str:
    if not isinstance(failed, httpx2.HTTPStatusError):
        return type(failed).__name__
    status = failed.response.status_code
    said = f", {failed.response.text[:_REFUSAL_LETTERS_LOGGED]}" if status in _NOT_UNDERSTOOD else ""
    return f"status {status}{said}"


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
