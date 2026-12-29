import asyncio

from voicewell.session.captions.writer import ToWrite, Written
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HAIKU, HaikuUse
from voicewell.shared.languages import LANGUAGES

_TOKENS_READ, _TOKENS_WRITTEN = 600, 50


class FakeWriter:
    def __init__(self, clock: Clock, delay: float) -> None:
        self._clock = clock
        self.delay = delay
        self.delay_in: dict[str, float] = {}
        self.fails = False
        self.used = HaikuUse(HAIKU, 0, 0)

    async def write(self, request: ToWrite) -> Written | None:
        await asyncio.sleep(0)
        await self._clock.sleep(self.delay_in.get(request.language, self.delay))
        if self.fails:
            return None
        self.used = self.used.and_more(_TOKENS_READ, output_tokens=_TOKENS_WRITTEN)
        words = request.best_hearing
        return Written(
            words,
            words if _is_written_in(words, language=request.language) else f"[{request.language}] {words.upper()}",
        )


def _is_written_in(words: str, *, language: str) -> bool:
    return any(LANGUAGES[language].writes(letter) for letter in words)
