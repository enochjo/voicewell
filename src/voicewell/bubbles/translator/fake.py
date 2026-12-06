"""The translator's one fake, for the session tests and the Bench's own tests (ADR 150): one fixed rule that is
plainly not a translation, so no test leans on answers like a real translator's."""

from voicewell.bubbles.translator import ToTranslate, Translation
from voicewell.clock import Clock


class FakeTranslator:
    """A Translator whose answer is the speech in capitals tagged with the Reading language, such as
    "[kor_Hang] GOOD MORNING", ending naturally where the speech ends in a full stop; that answer written in Hangul,
    each Latin letter swapped for its own Hangul syllable, A for 가, B for 각 and so on, when made `in_hangul`, as a
    translator writing Korean letters; or no answer while it `fails`, which it doesn't at first and a test may change
    at any time, as when the internet goes down. Each answer arrives `delay` seconds after it
    was asked for, on `clock`, the session's clock. `asked` is every translation asked of it, in the order asked."""

    def __init__(self, clock: Clock, delay: float, *, in_hangul: bool = False) -> None:
        self._clock = clock
        self._delay = delay
        self._in_hangul = in_hangul
        self.fails = False
        self.asked: list[ToTranslate] = []

    async def translate(self, asked: ToTranslate) -> Translation | None:
        self.asked.append(asked)
        await self._clock.sleep(self._delay)
        if self.fails:
            return None
        answer = f"[{asked.reading_language}] {asked.speech.upper()}"
        if self._in_hangul:
            answer = "".join(
                chr(0xAC00 + ord(letter.upper()) - ord("A")) if letter.isascii() and letter.isalpha() else letter
                for letter in answer
            )
        return Translation(answer, asked.speech.endswith("."))
