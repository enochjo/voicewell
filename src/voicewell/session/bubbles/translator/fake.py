import asyncio
from collections.abc import Awaitable, Callable

from voicewell.session.bubbles.translator import Clause, ToTranslate, Translation
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HaikuUse

_TOKENS_READ, _TOKENS_WRITTEN = 1000, 200
_CLAUSE_ENDS = (",", ".", "?", "!")


class FakeTranslator:
    def __init__(
        self,
        clock: Clock,
        delay: float,
        *,
        model: str = "the fake",
    ) -> None:
        self._model = model
        self._waits: Callable[[], Awaitable[object]] = lambda: clock.sleep(delay)
        self.fails = False
        self.requests: list[ToTranslate] = []
        self.used = HaikuUse(model, 0, 0)

    def answers_after(self, waits: Callable[[], Awaitable[object]]) -> None:
        self._waits = waits

    async def translate(self, request: ToTranslate) -> Translation | None:
        self.requests.append(request)
        await asyncio.sleep(0)
        await self._waits()
        if self.fails:
            return None
        words = " ".join(request.speech).split()
        ends = [number for number, word in enumerate(words, 1) if word.endswith(_CLAUSE_ENDS)]
        ends += [len(words)] if not ends or ends[-1] < len(words) else []
        clauses = tuple(
            Clause(end, " ".join([f"[{request.target_language}]", " ".join(words[start:end]).upper()]))
            for start, end in zip([0, *ends], ends, strict=False)
        )
        self.used = self.used.and_more(_TOKENS_READ, output_tokens=_TOKENS_WRITTEN)
        return Translation(clauses)

    def sent(self, request: ToTranslate) -> str:
        return f"{self._model!r} {request!r}"
