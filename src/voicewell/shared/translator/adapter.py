import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

import httpx2

from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.translator import Haiku, NoAnswer, OpenAiCompatible, ToFillIn, Translator, words_in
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
_KEY_REFUSED = frozenset({401, 403})
_NOT_FOUND = 404
_LETS_GO_WITHIN = httpx2.Timeout(10.0, connect=2.0)
_LOADS_WITHIN = httpx2.Timeout(900.0, connect=10.0)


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
    def ready_for_seconds(self) -> float: ...

    @property
    def unloaded_by(self) -> httpx2.Request | None: ...

    @property
    def haiku_used(self) -> HaikuUse: ...

    def request(self, asked: ToFillIn[object]) -> Mapping[str, object]: ...

    def refused(self, why: str) -> None: ...

    def answer(self, response: str) -> str | None: ...


@dataclass(frozen=True)
class _Greeting:
    spanish: str


_TO_GREET = ToFillIn(_Greeting, "Translate into Spanish.", "Good morning.", most_tokens=1024, thinks=False)


class _TranslatorOverTheWeb:
    def __init__(self, server: _Server, clock: Clock, *, made: Callable[[], httpx2.AsyncBaseTransport]) -> None:
        self._server = server
        self._clock = clock
        self._made = made
        self._answered_at: datetime | None = None

    @property
    def haiku_used(self) -> HaikuUse:
        return self._server.haiku_used

    async def made_ready(self) -> NoAnswer | None:
        if self._is_ready():
            return None
        try:
            greeting = self._filled_in(_TO_GREET, await self._response_to(_TO_GREET, within=_LOADS_WITHIN))
        except httpx2.HTTPError as failed:
            return _no_answer(failed)
        except ValueError:
            return NoAnswer("not_understood", "")
        return NoAnswer("not_filled_in", "") if greeting is None or words_in(greeting.spanish) is None else None

    async def let_go(self) -> None:
        server, unloads = self._server, self._server.unloaded_by
        if unloads is None:
            return
        self._answered_at = None
        unloads.headers.update(server.headers)
        try:
            async with httpx2.AsyncClient(timeout=_LETS_GO_WITHIN, transport=self._made()) as client:
                await client.send(unloads)
        except httpx2.HTTPError as failed:
            log.info("%s may still be in memory: %s", server.model, _without_the_key(failed))

    async def fill_in[Form](self, asked: ToFillIn[Form]) -> Form | None:
        server, tried = self._server, 1
        while True:
            try:
                response = await self._response_to(asked, within=httpx2.Timeout(server.wait_seconds))
            except httpx2.HTTPError as failed:
                log.warning("%s gave no answer on try %d: %s", server.model, tried, _without_the_key(failed))
                wait = _wait_to_ask_again(failed, tried)
                if wait is None:
                    return None
                await self._clock.sleep(wait)
                tried += 1
            else:
                return self._filled_in(asked, response)

    async def _response_to(self, asked: ToFillIn[object], *, within: httpx2.Timeout) -> str:
        server, request = self._server, self._server.request(asked)
        while True:
            try:
                async with httpx2.AsyncClient(
                    headers=dict(server.headers), timeout=within, transport=self._made()
                ) as client:
                    response = (await client.post(server.address, json=request)).raise_for_status()
            except httpx2.HTTPStatusError as failed:
                if failed.response.status_code not in _NOT_UNDERSTOOD:
                    raise
                server.refused(failed.response.text)
                if (simpler := server.request(asked)) == request:
                    raise
                request = simpler
            except httpx2.TimeoutException:
                self._answered_at = None
                raise
            else:
                self._answered_at = self._clock.now()
                return response.text

    def _is_ready(self) -> bool:
        since = self._answered_at
        return since is not None and (self._clock.now() - since).total_seconds() < self._server.ready_for_seconds

    def _filled_in[Form](self, asked: ToFillIn[Form], response: str) -> Form | None:
        model, answer = self._server.model, self._server.answer(response)
        if answer is None:
            log.warning("%s's answer was cut short at %s tokens", model, asked.most_tokens)
            return None
        try:
            return read_others(answer, asked.form)
        except ValueError as unreadable:
            log.warning("%s's answer can't be read: %s", model, unreadable)
            return None


def _no_answer(failed: httpx2.HTTPError) -> NoAnswer:
    if not isinstance(failed, httpx2.HTTPStatusError):
        is_slow = isinstance(failed, httpx2.TimeoutException) and not isinstance(failed, httpx2.ConnectTimeout)
        return NoAnswer("too_slow" if is_slow else "out_of_reach", type(failed).__name__)
    status = failed.response.status_code
    if status in _KEY_REFUSED:
        return NoAnswer("key_refused", f"status {status}")
    on_one_line = " ".join(failed.response.text.split())
    said = f"status {status}, {on_one_line[:_REFUSAL_LETTERS_LOGGED]}"
    return NoAnswer("not_found" if status == _NOT_FOUND else "refused", said)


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
