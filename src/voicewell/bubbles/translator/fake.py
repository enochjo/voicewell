"""The translator's one fake, for the session tests and the Bench's own tests: one fixed rule that is
plainly not a translation, so no test leans on answers like a real translator's."""

from collections.abc import Iterable

from voicewell.bubbles.translator import Guess, SaidWord, ToGuess, ToTranslate, Translation, as_translated
from voicewell.hearing import DROWNED_WORD, DrownedWord
from voicewell.clock import Clock


class FakeTranslator:
    """A Translator whose answer is the speech in capitals tagged with the Reading language, such as
    "[kor_Hang] GOOD MORNING"; that answer written in Hangul, each Latin letter swapped for its own Hangul syllable, A
    for 가, B for 각 and so on, when made `in_hangul`, as a translator writing Korean letters; or no answer while it
    `fails`, which it doesn't at first and a test may change at any time, as when the internet goes down, or once it
    has translated `answers_left` times, when a test sets it, as when the internet goes down mid-run. Each answer
    arrives `delay` seconds after it was asked for, on `clock`, the session's clock. `asked` is every translation asked
    of it, in the order asked.

    It keeps each Drowned word in its place, as every translator does. It guesses each Drowned word not yet guessed as
    the likeliest word heard there, or that nothing was said there where none was heard, or everywhere while it
    `guesses_nothing`, which a test may change at any time; or gives no answer while it `fails`,
    each guess arriving `delay` seconds after it was asked for too. `guessed` is every guess asked of it, in the order
    asked."""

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
        return Translation(answer)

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
            )
        )


def said_in(speech: Iterable[SaidWord]) -> str:
    """`speech`, words asked of a translator, as a test reads them: one line of text, each Drowned word "…", or its
    guess in square brackets once guessed."""
    return " ".join(
        word if isinstance(word, str) else DROWNED_WORD if word.guess is None else f"[{word.guess}]" for word in speech
    )
