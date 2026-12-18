"""The translator's one fake, for the session tests and the Benchmark's own tests: one fixed rule that is
plainly not a translation, so no test leans on answers like a real translator's."""

import asyncio

from voicewell.anthropic import TokensUsed
from voicewell.bubbles.translator import Clause, ToTranslate, Translation
from voicewell.clock import Clock


# What each answer the fake gives costs, in US cents.
CENTS_AN_ANSWER = 1.0
# The tokens each answer the fake gives is charged for, read and written.
TOKENS_AN_ANSWER = TokensUsed(1000, 200)
# What ends a clause of the fake's answers: a comma or anything that ends a sentence.
_CLAUSE_ENDS = (",", ".", "?", "!")


class FakeTranslator:
    """A Translator answering one clause per comma or sentence end in capitals tagged with the Target language,
    "[kor_Hang] GOOD MORNING,", in Hangul if `in_hangul`, each letter as `each_letter_as`, as any `model`; each `delay`
    s later on `clock`, for 1 cent and TOKENS_AN_ANSWER, summed in `used`. Knobs below; `requests` holds each
    Translation request, in order; `most_at_once` the most at once."""

    def __init__(
        self,
        clock: Clock,
        delay: float,
        *,
        in_hangul: bool = False,
        each_letter_as: str | None = None,
        model: str = "the fake",
    ) -> None:
        self._clock = clock
        self._model = model
        self._delay = delay
        self._in_hangul = in_hangul
        self._each_letter_as = each_letter_as
        # A test may make it fail, stop after answers, say clauses again, or leave clauses bare.
        self.fails = False
        self.answers_left: int | None = None
        self.repeats = False
        self.untagged = False
        self.requests: list[ToTranslate] = []
        self.most_at_once = 0
        self._at_once = 0
        self.used = TokensUsed(0, 0)

    async def translate(self, request: ToTranslate) -> Translation | None:
        self.requests.append(request)
        self._at_once += 1
        self.most_at_once = max(self.most_at_once, self._at_once)
        try:
            # Lets whatever else is asking ask meanwhile, as a real translator's wait would.
            await asyncio.sleep(0)
            await self._clock.sleep(self._delay)
        finally:
            self._at_once -= 1
        if self.fails or self.answers_left == 0:
            return None
        if self.answers_left is not None:
            self.answers_left -= 1
        words = " ".join(request.speech).split()
        ends = [number for number, word in enumerate(words, 1) if word.endswith(_CLAUSE_ENDS)]
        ends += [len(words)] if not ends or ends[-1] < len(words) else []
        starts = [0] * len(ends) if self.repeats else [0, *ends]
        tag = [] if self.untagged else [f"[{request.target_language}]"]
        clauses = tuple(
            Clause(end, self._written(" ".join([*tag, " ".join(words[start:end]).upper()])))
            for start, end in zip(starts, ends, strict=False)
        )
        self.used += TOKENS_AN_ANSWER
        return Translation(clauses, CENTS_AN_ANSWER)

    def sent(self, request: ToTranslate) -> str:
        """The request `request` whole, as the adapter's `sent` gives it: the model it is asked as, every knob changing
        how the fake answers, standing for Haiku's instructions, and every word asked."""
        rule = (
            self._model,
            self._in_hangul,
            self._each_letter_as,
            self.repeats,
            self.untagged,
        )
        return f"{rule!r} {request!r}"

    def _written(self, answer: str) -> str:
        if self._each_letter_as is not None:
            written = self._each_letter_as
            return "".join(written if letter.isascii() and letter.isalpha() else letter for letter in answer)
        if not self._in_hangul:
            return answer
        return "".join(
            chr(0xAC00 + ord(letter.upper()) - ord("A")) if letter.isascii() and letter.isalpha() else letter
            for letter in answer
        )
