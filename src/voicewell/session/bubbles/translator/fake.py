"""The translator's one fake, for the session tests and the Benchmark's own tests: one fixed rule that is
plainly not a translation, so no test leans on answers like a real translator's."""

import asyncio

from voicewell.session.bubbles.translator import Clause, ToTranslate, Translation
from voicewell.shared.anthropic import TokensUsed
from voicewell.shared.clock import Clock

# What each answer the fake gives costs, in US cents.
CENTS_AN_ANSWER = 1.0
# The tokens each answer the fake gives is charged for, read and written.
TOKENS_AN_ANSWER = TokensUsed(1000, 200)
# What ends a clause of the fake's answers: a comma or anything that ends a sentence.
_CLAUSE_ENDS = (",", ".", "?", "!")


class FakeTranslator:
    """A Translator answering one clause per comma or sentence end in capitals tagged with the Target language,
    "[kor_Hang] GOOD MORNING,", as any `model`; each `delay` s later on `clock`, for 1 cent and TOKENS_AN_ANSWER, summed
    in `used`; or failing each while `fails`. `requests` holds each Translation request, in order."""

    def __init__(
        self,
        clock: Clock,
        delay: float,
        *,
        model: str = "the fake",
    ) -> None:
        self._clock = clock
        self._model = model
        self._delay = delay
        self.fails = False
        self.requests: list[ToTranslate] = []
        self.used = TokensUsed(0, 0)

    async def translate(self, request: ToTranslate) -> Translation | None:
        self.requests.append(request)
        # Lets whatever else is asking ask meanwhile, as a real translator's wait would.
        await asyncio.sleep(0)
        await self._clock.sleep(self._delay)
        if self.fails:
            return None
        words = " ".join(request.speech).split()
        ends = [number for number, word in enumerate(words, 1) if word.endswith(_CLAUSE_ENDS)]
        ends += [len(words)] if not ends or ends[-1] < len(words) else []
        clauses = tuple(
            Clause(end, " ".join([f"[{request.target_language}]", " ".join(words[start:end]).upper()]))
            for start, end in zip([0, *ends], ends, strict=False)
        )
        self.used += TOKENS_AN_ANSWER
        return Translation(clauses, CENTS_AN_ANSWER)

    def sent(self, request: ToTranslate) -> str:
        """The request `request` whole, as the adapter's `sent` gives it: the model it is asked as and every word
        asked."""
        return f"{self._model!r} {request!r}"
