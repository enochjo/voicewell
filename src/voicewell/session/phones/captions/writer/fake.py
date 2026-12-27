import asyncio
from collections.abc import Awaitable, Callable

from voicewell.session.phones.captions.writer import ToWrite, Written
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.languages import LANGUAGES

_TOKENS_READ, _TOKENS_WRITTEN = 600, 50


class FakeWriter:
    def __init__(self, clock: Clock, delay: float, *, model: str = "the fake") -> None:
        self._waits: Callable[[], Awaitable[object]] = lambda: clock.sleep(delay)
        self.fails = False
        self.requests: list[ToWrite] = []
        self.used = HaikuUse(model, 0, 0)

    def answers_after(self, waits: Callable[[], Awaitable[object]]) -> None:
        self._waits = waits

    async def write(self, request: ToWrite) -> Written | None:
        self.requests.append(request)
        await asyncio.sleep(0)
        await self._waits()
        if self.fails:
            return None
        self.used = self.used.and_more(_TOKENS_READ, output_tokens=_TOKENS_WRITTEN)
        words = request.hearings[-1]
        return Written(
            words,
            words if _is_written_in(words, language=request.language) else f"[{request.language}] {words.upper()}",
        )


def _is_written_in(words: str, *, language: str) -> bool:
    return any(LANGUAGES[language].writes(letter) for letter in words)
