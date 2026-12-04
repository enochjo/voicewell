"""The translator's one fake, for the session tests and the Bench's own tests (ADR 150): one fixed rule that is
plainly not a translation, so no test leans on answers like a real translator's."""

from voicewell.bubbles.translator import ToTranslate, Translation
from voicewell.clock import Clock


class FakeTranslator:
    """A Translator whose answer is the speech in capitals tagged with the Reading language, such as
    "[kor_Hang] GOOD MORNING", ending naturally where the speech ends in a full stop; or no answer while it `fails`,
    which it doesn't at first and a test may change at any time, as when the internet goes down. Each answer arrives `delay` seconds after it
    was asked for, on `clock`, the session's clock. `asked` is every translation asked of it, in the order asked."""

    def __init__(self, clock: Clock, delay: float) -> None:
        self._clock = clock
        self._delay = delay
        self.fails = False
        self.asked: list[ToTranslate] = []

    async def translate(self, asked: ToTranslate) -> Translation | None:
        self.asked.append(asked)
        await self._clock.sleep(self._delay)
        if self.fails:
            return None
        return Translation(f"[{asked.reading_language}] {asked.speech.upper()}", asked.speech.endswith("."))
