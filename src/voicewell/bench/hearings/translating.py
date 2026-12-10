"""How a Test clip is read on the Bench: as heard, or translated by the live translator into its reading language (spec
#470), `scripts/bench --translate`."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar, Literal

from voicewell.bench.stopped import Stopped
from voicewell.bubbles.translator import ToTranslate, Translation, Translator
from voicewell.clock import Clock
from voicewell.clock.stepped import SteppedClock
from voicewell.played_table import TODAYS_BUBBLE_DIALS, BubbleDials, timed_on

KOREAN = "kor_Hang"


def in_korean(words: str) -> ToTranslate:
    """`words`, said with nothing before them, to translate into Korean."""
    return ToTranslate(words, KOREAN, (), "")


_CHECK = in_korean("Good morning, everyone.")


@dataclass(frozen=True)
class AsHeard:
    """Needs no internet. `language` names it in the Watching file."""

    language: ClassVar[Literal["english"]] = "english"


AS_HEARD = AsHeard()


@dataclass(frozen=True)
class Translating:
    """Each translation takes as long on a clip's session clock as it took on `clock`, the Mac's (spec #470). Translated
    means Korean: `into` is the translator's code for it, `named` its name as a person reads it, and `language` names
    it in the Watching file."""

    into: ClassVar[str] = KOREAN
    named: ClassVar[str] = "Korean"
    language: ClassVar[Literal["korean"]] = "korean"

    translator: Translator
    clock: Clock
    bubble_dials: BubbleDials


def stop_unless_the_translator_answers(reading: AsHeard | Translating) -> None:
    """Asks a translated reading's translator for one small translation, raising Stopped when it gives no whole answer;
    read as heard, asks nothing."""
    match reading:
        case AsHeard():
            pass
        case Translating(translator):
            if asyncio.run(translator.translate(_CHECK)) is None:
                raise Stopped(
                    "Nothing was played: a translated run's first, small translation failed, so this Mac has no "
                    "internet, Anthropic is down, or it refused the Anthropic key. Run scripts/check-accounts, then "
                    "run the Bench again."
                )


class ReadingOneClip:
    """How one play of a Test clip, or of its true words, is read, as `reading` says, noting whether every live
    translation gave a whole answer. One is made for each play."""

    def __init__(self, reading: AsHeard | Translating) -> None:
        self._reading = reading
        self._failed = False

    @property
    def reads_in(self) -> str | None:
        """The language every Phone reads in, or None to read as heard."""
        match self._reading:
            case AsHeard():
                return None
            case Translating(into=into):
                return into

    @property
    def bubble_dials(self) -> BubbleDials:
        """The Bubble dials the play shows with: today's, read as heard."""
        match self._reading:
            case AsHeard():
                return TODAYS_BUBBLE_DIALS
            case Translating(bubble_dials=bubble_dials):
                return bubble_dials

    def translator(self, session_clock: SteppedClock) -> Translator:
        """The translator the play asks, each translation taking as long on `session_clock` as on the Mac's clock; read
        as heard, one that is never asked."""
        match self._reading:
            case AsHeard():
                return _NEVER_ASKED
            case Translating(translator, clock):
                return timed_on(clock, _NotingFailures(translator, self._answered))(session_clock)

    @property
    def answered(self) -> bool:
        """Whether every live translation so far gave a whole answer; always, read as heard."""
        return not self._failed

    def _answered(self, answer: Translation | None) -> None:
        self._failed = self._failed or answer is None


class _NeverAsked:
    """Read as heard, no Phone reads another language, so Bubbles never asks for a translation."""

    async def translate(self, asked: ToTranslate) -> Translation | None:
        raise AssertionError(f'Read as heard, a translation of "{asked.speech}" was asked for.')


_NEVER_ASKED = _NeverAsked()


class _NotingFailures:
    """`translator`, telling `answered` of each answer, None when it gave no whole one."""

    def __init__(self, translator: Translator, answered: Callable[[Translation | None], None]) -> None:
        self._translator = translator
        self._answered = answered

    async def translate(self, asked: ToTranslate) -> Translation | None:
        answer = await self._translator.translate(asked)
        self._answered(answer)
        return answer
