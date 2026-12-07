"""How a Test clip is read on the Bench: as heard, or translated by the live translator into its reading language (spec
#470), `scripts/bench --translate`."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from voicewell.bench.stopped import Stopped
from voicewell.bubbles.translator import ToTranslate, Translation, Translator
from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock import Clock
from voicewell.clock.fake import SteppedClock
from voicewell.played_table import TODAYS_BUBBLE_DIALS, BubbleDials, timed_on

KOREAN = "kor_Hang"
_CHECK = ToTranslate("Good morning, everyone.", KOREAN, (), "")


@dataclass(frozen=True)
class AsHeard:
    """Needs no internet."""


AS_HEARD = AsHeard()


@dataclass(frozen=True)
class Translating:
    """Each translation takes as long on a clip's session clock as it took on `clock`, the Mac's (spec #470)."""

    translator: Translator
    clock: Clock
    bubble_dials: BubbleDials


def check(reading: AsHeard | Translating) -> None:
    if isinstance(reading, Translating) and asyncio.run(reading.translator.translate(_CHECK)) is None:
        raise Stopped(
            "Nothing was played: a translated run's first, small translation failed, so this Mac has no "
            "internet, Anthropic is down, or it refused the Anthropic key. Run scripts/check-accounts, then "
            "run the Bench again."
        )


class ClipReading:
    def __init__(self, reading: AsHeard | Translating) -> None:
        self._reading = reading
        self._failed = False

    @property
    def reads_in(self) -> str | None:
        match self._reading:
            case AsHeard():
                return None
            case Translating():
                return KOREAN

    @property
    def bubble_dials(self) -> BubbleDials:
        match self._reading:
            case AsHeard():
                return TODAYS_BUBBLE_DIALS
            case Translating(bubble_dials=bubble_dials):
                return bubble_dials

    def translator(self, session_clock: SteppedClock) -> Translator:
        match self._reading:
            case AsHeard():
                # Nobody reads another language, so it is never asked.
                return FakeTranslator(session_clock, delay=0)
            case Translating(translator, clock):
                return timed_on(clock, _Counted(translator, self._answered))(session_clock)

    @property
    def answered(self) -> bool:
        """Whether every live translation so far gave a whole answer; always, read as heard."""
        return not self._failed

    def _answered(self, answer: Translation | None) -> None:
        self._failed = self._failed or answer is None


class _Counted:
    def __init__(self, translator: Translator, answered: Callable[[Translation | None], None]) -> None:
        self._translator = translator
        self._answered = answered

    async def translate(self, asked: ToTranslate) -> Translation | None:
        answer = await self._translator.translate(asked)
        self._answered(answer)
        return answer
