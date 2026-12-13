"""How a Test clip is read on the Bench: as heard, or translated by the live translator into its reading language,
`scripts/bench --translate`."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar, Literal

from voicewell.bench.stopped import Stopped
from voicewell.bubbles.translator import (
    Guess,
    GuessToTranslate,
    ToGuess,
    ToTranslate,
    TranslatedGuess,
    Translation,
    Translator,
)
from voicewell.clock import Clock
from voicewell.clock.stepped import SteppedClock
from voicewell.played_table import TODAYS_BUBBLE_DIALS, BubbleDials, timed_on

KOREAN = "kor_Hang"


def in_korean(words: str) -> ToTranslate:
    """`words`, said with nothing before them, to translate into Korean."""
    return ToTranslate(tuple(words.split()), KOREAN, (), True)


_CHECK = in_korean("Good morning, everyone.")


@dataclass(frozen=True)
class Guessing:
    """Each "…" guessed by `guesser`, as the app guesses on the Mac, each guess taking as long on a clip's session
    clock as it took on `clock`, the Mac's."""

    guesser: Translator
    clock: Clock


@dataclass(frozen=True)
class AsHeard:
    """Every Phone reads as heard: with `guessing`, each "…" is guessed as `guessing` says, and nothing is translated;
    without, it needs no internet and each "…" stays. `language` names it in the Watching file."""

    language: ClassVar[Literal["english"]] = "english"

    guessing: Guessing | None = None


AS_HEARD = AsHeard()


@dataclass(frozen=True)
class Translating:
    """Each translation takes as long on a clip's session clock as it took on `clock`, the Mac's. Translated
    means Korean: `into` is the translator's code for it, `named` its name as a person reads it, and `language` names
    it in the Watching file."""

    into: ClassVar[str] = KOREAN
    named: ClassVar[str] = "Korean"
    language: ClassVar[Literal["korean"]] = "korean"

    translator: Translator
    clock: Clock
    bubble_dials: BubbleDials


def stop_unless_the_translator_answers(reading: AsHeard | Translating) -> None:
    """Asks a translated reading's translator, or the guesser of a reading as heard that guesses, for one small
    translation, raising Stopped when it gives no whole answer; read as heard with no guessing, asks nothing."""
    translator: Translator
    match reading:
        case AsHeard(guessing):
            if guessing is None:
                return
            translator = guessing.guesser
        case Translating(translator):
            pass
    if asyncio.run(translator.translate(_CHECK)) is None:
        raise Stopped(
            "Nothing was played: a run's first, small translation failed, so this Mac has no internet, Anthropic is "
            "down, or it refused the Anthropic key. Run scripts/check-accounts, then run the Bench again."
        )


class ReadingOneClip:
    """How one play of a Test clip, or of its true words, is read, as `reading` says, noting whether every live
    translation gave a whole answer, and what translating and guessing cost. One is made for each play."""

    def __init__(self, reading: AsHeard | Translating) -> None:
        self._reading = reading
        self._failed = False
        self._cents = 0.0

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
        """The translator the play asks, each translation and guess taking as long on `session_clock` as on the Mac's
        clock; read as heard, one never asked to translate, guessing as the reading says."""
        match self._reading:
            case AsHeard(guessing):
                if guessing is None:
                    return _NEVER_ASKED
                return timed_on(guessing.clock, _OnlyGuessing(guessing.guesser))(session_clock)
            case Translating(translator, clock):
                return timed_on(clock, _Noting(translator, self._answered))(session_clock)

    @property
    def answered(self) -> bool:
        """Whether every live translation so far gave a whole answer; always, read as heard."""
        return not self._failed

    @property
    def cents(self) -> float:
        """What every live translation and guess so far, and every guess put into Korean, cost, in US cents; nothing,
        read as heard."""
        return self._cents

    def _answered(self, answer: Translation | Guess | TranslatedGuess | None, failed: bool) -> None:
        self._failed = self._failed or failed
        self._cents += 0.0 if answer is None else answer.cents


class _NeverAsked:
    """Read as heard, no Phone reads another language, so Bubbles never asks for a translation; and, needing no
    internet, it guesses nothing, so each "…" stays."""

    async def translate(self, asked: ToTranslate) -> Translation | None:
        raise AssertionError(f'Read as heard, a translation of "{asked.speech}" was asked for.')

    async def guess(self, asked: ToGuess) -> Guess | None:
        return None

    async def translate_guess(self, asked: GuessToTranslate) -> TranslatedGuess | None:
        raise AssertionError(f'Read as heard, a guess in "{asked.speech}" was asked to be put into a Reading language.')


_NEVER_ASKED = _NeverAsked()


class _OnlyGuessing:
    """Read as heard, no Phone reads another language, so Bubbles never asks for a translation; each "…" is guessed by
    `guesser`."""

    def __init__(self, guesser: Translator) -> None:
        self._guesser = guesser

    async def translate(self, asked: ToTranslate) -> Translation | None:
        raise AssertionError(f'Read as heard, a translation of "{asked.speech}" was asked for.')

    async def guess(self, asked: ToGuess) -> Guess | None:
        return await self._guesser.guess(asked)

    async def translate_guess(self, asked: GuessToTranslate) -> TranslatedGuess | None:
        raise AssertionError(f'Read as heard, a guess in "{asked.speech}" was asked to be put into a Reading language.')


class _Noting:
    """`translator`, telling `answered` of each answer and whether it failed: a translation fails when it gave no whole
    one; a guess, or a guess put into Korean, that gave none is no failure, as its "…" stays."""

    def __init__(
        self, translator: Translator, answered: Callable[[Translation | Guess | TranslatedGuess | None, bool], None]
    ) -> None:
        self._translator = translator
        self._answered = answered

    async def translate(self, asked: ToTranslate) -> Translation | None:
        answer = await self._translator.translate(asked)
        self._answered(answer, answer is None)
        return answer

    async def guess(self, asked: ToGuess) -> Guess | None:
        answer = await self._translator.guess(asked)
        self._answered(answer, False)
        return answer

    async def translate_guess(self, asked: GuessToTranslate) -> TranslatedGuess | None:
        answer = await self._translator.translate_guess(asked)
        self._answered(answer, False)
        return answer
