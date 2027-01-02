import asyncio
from collections.abc import Callable, Mapping
from dataclasses import replace

from voicewell.session.messages import Words, joined, sure
from voicewell.session.writer import ToRead, ToTranslate
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import NO_HAIKU

_TOKENS_READ, _TOKENS_WRITTEN = 600, 50


class FakeWriter:
    def __init__(
        self,
        clock: Clock,
        delay: float,
        *,
        delay_in: Mapping[str, float] = {},
        suggests: Callable[[ToRead], tuple[str, ...]] = lambda request: request.hearings,
        fails: Callable[[ToRead | ToTranslate], bool] = lambda _request: False,
    ) -> None:
        self._clock = clock
        self.delay = delay
        self._delay_in = delay_in
        self._suggests = suggests
        self._fails = fails
        self.haiku_used = NO_HAIKU

    async def readings(self, request: ToRead) -> tuple[str, ...] | None:
        readings = self._suggests(request)
        return readings if await self._answers(request, self.delay) else None

    async def translated(self, request: ToTranslate) -> Words | None:
        translated = joined(
            sure(f"[{request.into}]"), tuple(replace(part, says=part.says.upper()) for part in request.words)
        )
        delay = self._delay_in.get(request.into, self.delay)
        return translated if await self._answers(request, delay) else None

    async def _answers(self, request: ToRead | ToTranslate, delay: float) -> bool:
        await asyncio.sleep(0)
        await self._clock.sleep(delay)
        if self._fails(request):
            return False
        self.haiku_used = self.haiku_used.and_more(_TOKENS_READ, output_tokens=_TOKENS_WRITTEN)
        return True
