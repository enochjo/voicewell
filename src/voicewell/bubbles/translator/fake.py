"""The translator's one fake, for the session tests and the Benchmark's own tests: one fixed rule that is
plainly not a translation, so no test leans on answers like a real translator's."""

import asyncio
import re
from collections.abc import Iterable

from voicewell.bubbles.translator import (
    TranslatorRequest,
    Clause,
    Guess,
    GuessToTranslate,
    SaidWord,
    ToGuess,
    ToTranslate,
    TranslatedGuess,
    Translation,
    as_translated,
)
from voicewell.hearing import DROWNED_WORD, DrownedWord
from voicewell.clock import Clock


# What each answer the fake gives costs, in US cents.
CENTS_AN_ANSWER = 1.0
# What ends a clause of the fake's answers: a comma or anything that ends a sentence.
_CLAUSE_ENDS = (",", ".", "?", "!")


class FakeTranslator:
    """A Translator answering one clause per comma or sentence end in capitals tagged with the Target language,
    "[kor_Hang] GOOD MORNING,", in Hangul if `in_hangul`, each letter as `each_letter_as`, as any `model`; guessing the
    likeliest heard; a guess in a Target language as "kor_Hang:HALL"; each `delay` s later on `clock`, for 1 cent. Knobs
    below; `requests`, `guessed` hold each Translation request and guess, in order; `most_at_once` the most at once."""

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
        # A test may make it fail, stop after answers, guess nothing said or each guess unlike and slower than the last,
        # write each "…" otherwise or unspaced, say clauses again, fail to put guesses into words, or leave clauses bare.
        self.fails = False
        self.answers_left: int | None = None
        self.guesses_nothing = False
        self.fickle = False
        self.each_drowned_word_written = 1
        self.drowned_words_unspaced = False
        self.translates_guesses = True
        self.repeats = False
        self.untagged = False
        self.requests: list[ToTranslate] = []
        self.guessed: list[ToGuess] = []
        self.most_at_once = 0
        self._at_once = 0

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
        words = as_translated(request.speech).split()
        ends = [number for number, word in enumerate(words, 1) if word.endswith(_CLAUSE_ENDS)]
        ends += [len(words)] if not ends or ends[-1] < len(words) else []
        written = [
            " ".join([DROWNED_WORD] * self.each_drowned_word_written) if word == DROWNED_WORD else word
            for word in words
        ]
        starts = [0] * len(ends) if self.repeats else [0, *ends]
        tag = [] if self.untagged else [f"[{request.target_language}]"]
        clauses = tuple(
            Clause(end, self._unspaced(self._written(" ".join([*tag, " ".join(written[start:end]).upper()]))))
            for start, end in zip(starts, ends, strict=False)
        )
        return Translation(clauses, CENTS_AN_ANSWER)

    def _unspaced(self, answer: str) -> str:
        return re.sub(rf"\s*{DROWNED_WORD}\s*", DROWNED_WORD, answer) if self.drowned_words_unspaced else answer

    def sent(self, request: TranslatorRequest) -> str:
        """The request `request` whole, as the adapter's `sent` gives it: the model it is asked as, every knob changing
        how the fake answers, standing for Haiku's instructions, and every word asked."""
        rule = (
            self._model,
            self._in_hangul,
            self._each_letter_as,
            self.each_drowned_word_written,
            self.drowned_words_unspaced,
            self.repeats,
            self.untagged,
            self.guesses_nothing,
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

    async def guess(self, request: ToGuess) -> Guess | None:
        self.guessed.append(request)
        # A fickle fake's nth guess takes n seconds more, and ends each word it guesses with n.
        fickle = len(self.guessed) if self.fickle else 0
        await self._clock.sleep(self._delay + fickle)
        if self.fails:
            return None
        return Guess(
            tuple(
                None if self.guesses_nothing or not word.heard else f"{word.heard[0][0]}{fickle or ''}"
                for word in request.speech
                if isinstance(word, DrownedWord) and word.guess is None
            ),
            CENTS_AN_ANSWER,
        )

    async def translate_guess(self, request: GuessToTranslate) -> TranslatedGuess | None:
        await self._clock.sleep(self._delay)
        guessed = request.speech[request.place]
        assert isinstance(guessed, DrownedWord) and guessed.guess is not None, "only a Guessed word is put into words"
        if self.fails or not self.translates_guesses:
            return None
        return TranslatedGuess(self._written(f"{request.target_language}:{guessed.guess.upper()}"), CENTS_AN_ANSWER)


def said_in(speech: Iterable[SaidWord]) -> str:
    """`speech`, words asked of a translator, as a test reads them: one line of text, each Drowned word "…", or its
    guess in square brackets once guessed."""
    return " ".join(
        word if isinstance(word, str) else DROWNED_WORD if word.guess is None else f"[{word.guess}]" for word in speech
    )
