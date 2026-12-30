import asyncio
from collections.abc import Callable, Mapping
from datetime import timedelta

from voicewell.session.writer import ToRead, ToTranslate
from voicewell.shared.anthropic import HaikuFailed
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HAIKU, HaikuUse
from voicewell.shared.languages import Language

_TOKENS_READ, _TOKENS_WRITTEN = 600, 50


class FakeWriter:
    def __init__(
        self,
        clock: Clock,
        delay: float,
        *,
        delay_in: Mapping[Language, float] = {},
        suggests: Callable[[ToRead], tuple[str, ...]] = lambda request: request.hearings,
        fails: Callable[[ToRead | ToTranslate], bool] = lambda _request: False,
    ) -> None:
        self._clock = clock
        self.delay = delay
        self._delay_in = delay_in
        self._suggests = suggests
        self._fails = fails
        self.used = HaikuUse(HAIKU, 0, 0)

    async def readings(self, request: ToRead) -> tuple[str, ...]:
        await self._answers(request, self.delay)
        return self._suggests(request)

    async def translated(self, request: ToTranslate) -> str:
        await self._answers(request, self._delay_in.get(request.into, self.delay))
        return f"[{request.into}] {request.said.words.upper()}"

    async def _answers(self, request: ToRead | ToTranslate, delay: float) -> None:
        await asyncio.sleep(0)
        await self._clock.sleep(timedelta(seconds=delay))
        if self._fails(request):
            raise HaikuFailed("the fake Haiku gave no answer")
        self.used = self.used.and_more(_TOKENS_READ, output_tokens=_TOKENS_WRITTEN)
