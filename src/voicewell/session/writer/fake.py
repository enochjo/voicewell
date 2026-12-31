import asyncio
import math
from collections.abc import Callable, Mapping, Sequence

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
        self.words_a_second = math.inf
        self._writes_one = asyncio.Lock()
        self.haiku_used = NO_HAIKU

    async def readings(self, request: ToRead) -> tuple[str, ...] | None:
        readings = self._suggests(request)
        return readings if await self._answers(request, self.delay, writes=readings) else None

    async def translated(self, request: ToTranslate) -> str | None:
        translated = f"[{request.into}] {request.said.words.upper()}"
        delay = self._delay_in.get(request.into, self.delay)
        return translated if await self._answers(request, delay, writes=[translated]) else None

    async def _answers(self, request: ToRead | ToTranslate, delay: float, *, writes: Sequence[str]) -> bool:
        await asyncio.sleep(0)
        async with self._writes_one:
            await self._clock.sleep(len(" ".join(writes).split()) / self.words_a_second)
        await self._clock.sleep(delay)
        if self._fails(request):
            return False
        self.haiku_used = self.haiku_used.and_more(_TOKENS_READ, output_tokens=_TOKENS_WRITTEN)
        return True
