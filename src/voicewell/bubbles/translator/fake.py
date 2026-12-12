"""The translator's one fake, for the session tests and the Bench's own tests: one fixed rule that is
plainly not a translation, so no test leans on answers like a real translator's."""

from collections.abc import Iterable

from voicewell.bubbles.translator import Guess, SaidWord, ToGuess, ToTranslate, Translation, as_translated
from voicewell.hearing import DROWNED_WORD, DrownedWord
from voicewell.clock import Clock


# What each answer the fake gives costs, in US cents.
CENTS_AN_ANSWER = 1.0


class FakeTranslator:
    """A Translator answering the speech in capitals tagged with the Reading language, such as "[kor_Hang] GOOD
    MORNING", in Hangul letters when `in_hangul`, and guessing each Drowned word the likeliest word heard; each answer
    `delay` seconds later on `clock`, costing one US cent. A test may make it `fails`, stop after `answers_left`
    answers, or `guesses_nothing`. `asked` and `guessed` hold every translation and guess asked of it, in order."""

    def __init__(self, clock: Clock, delay: float, *, in_hangul: bool = False) -> None:
        self._clock = clock
        self._delay = delay
        self._in_hangul = in_hangul
        self.fails = False
        self.answers_left: int | None = None
        self.guesses_nothing = False
        self.asked: list[ToTranslate] = []
        self.guessed: list[ToGuess] = []

    async def translate(self, asked: ToTranslate) -> Translation | None:
        self.asked.append(asked)
        await self._clock.sleep(self._delay)
        if self.fails or self.answers_left == 0:
            return None
        if self.answers_left is not None:
            self.answers_left -= 1
        answer = f"[{asked.reading_language}] {as_translated(asked.speech).upper()}"
        if self._in_hangul:
            answer = "".join(
                chr(0xAC00 + ord(letter.upper()) - ord("A")) if letter.isascii() and letter.isalpha() else letter
                for letter in answer
            )
        return Translation(answer, CENTS_AN_ANSWER)

    async def guess(self, asked: ToGuess) -> Guess | None:
        self.guessed.append(asked)
        await self._clock.sleep(self._delay)
        if self.fails:
            return None
        return Guess(
            tuple(
                None if self.guesses_nothing or not word.heard else word.heard[0][0]
                for word in asked.speech
                if isinstance(word, DrownedWord) and word.guess is None
            ),
            CENTS_AN_ANSWER,
        )


def said_in(speech: Iterable[SaidWord]) -> str:
    """`speech`, words asked of a translator, as a test reads them: one line of text, each Drowned word "…", or its
    guess in square brackets once guessed."""
    return " ".join(
        word if isinstance(word, str) else DROWNED_WORD if word.guess is None else f"[{word.guess}]" for word in speech
    )
