from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from voicewell.session.hearing import LiveTurn, SettledTurn, TurnGone
from voicewell.session.listener import HeardAs
from voicewell.session.spoken_words import letters
from voicewell.session.voices import Voices
from voicewell.session.writer import Said, ToRead, Writer, answer_to
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import Work

__all__ = ["TURNS_BEFORE", "Settled", "StillSaid", "Turns"]

TURNS_BEFORE = 12
_MOST_HABIT = 50.0
_A_READING_GAINS_PER_LETTER = 1.0
_IN_DOUBT_PER_LETTER = -1.0


@dataclass(frozen=True)
class StillSaid:
    words: str


@dataclass(frozen=True)
class Settled:
    language: str
    said: Said
    or_perhaps: tuple[str, ...]
    before: tuple[Said, ...]
    sure: bool
    may_change: bool
    start: datetime
    end: datetime
    fits: Mapping[str, float]

    def same_words_as(self, other: "Settled") -> bool:
        return self.language == other.language and letters(self.said.words) == letters(other.said.words)


class Turns:
    def __init__(
        self, writer: Writer, clock: Clock, *, voices: Voices, work: Work, tell: Callable[[int], None]
    ) -> None:
        self._writer = writer
        self._clock = clock
        self._voices = voices
        self._work = work
        self._tell = tell
        self._turns: dict[int, StillSaid | Settled] = {}

    def now(self, turn: int) -> StillSaid | Settled | None:
        return self._turns.get(turn)

    def still_changing(self) -> Sequence[int]:
        return [turn for turn, now in self._turns.items() if isinstance(now, StillSaid) or now.may_change]

    def heard(self, what: LiveTurn | SettledTurn | TurnGone) -> None:
        match what:
            case TurnGone(turn):
                self._gone(turn)
            case LiveTurn(turn, seconds, heard):
                self._voices.heard(turn, heard.voiceprint, seconds, settled=False)
                self._is_now(turn, StillSaid(heard.words))
            case SettledTurn(turn, seconds, heard):
                self._voices.heard(turn, heard.voiceprint, seconds, settled=True)
                self._settled(what)

    def _gone(self, turn: int) -> None:
        self._turns.pop(turn, None)
        self._voices.gone(turn)
        self._tell(turn)

    def _is_now(self, turn: int, now: StillSaid | Settled) -> None:
        self._turns[turn] = now
        self._tell(turn)

    def _settled(self, what: SettledTurn) -> None:
        fits: dict[str, float] = {}
        for each in _fittest_first(what.heard.hearings):
            fits.setdefault(each.language, each.fit)
        language = self._likeliest_language(what.id, fits)
        hearings = _fittest_first([each for each in what.heard.hearings if each.language == language])
        said = Settled(
            language,
            Said(self._voices.who_said(what.id), hearings[0].words),
            _or_perhaps(hearings[0], hearings),
            self._before(what.id),
            _is_sure(hearings[0]),
            may_change=True,
            start=what.start,
            end=what.end,
            fits=fits,
        )
        self._is_now(what.id, said)
        self._work.start(self._read(what, said, hearings))

    def _likeliest_language(self, turn: int, fits: Mapping[str, float]) -> str:
        habits, voice = Counter[str](), self._voices.who_said(turn)
        for other, said in self._all_settled():
            if other != turn and self._voices.who_said(other) == voice:
                best = max(said.fits.values())
                habits.update({language: said.fits.get(language, best - _MOST_HABIT) - best for language in fits})
        strongest = max(habits.values(), default=0.0)
        return max(fits, key=lambda each: fits[each] + max(habits[each] - strongest, -_MOST_HABIT))

    async def _read(self, what: SettledTurn, said: Settled, hearings: Sequence[HeardAs]) -> None:
        best_last = tuple(dict.fromkeys(each.words for each in reversed(hearings)))
        left_as_heard = replace(said, may_change=False)

        def leaves_it_as_heard() -> None:
            if self._turns.get(what.id) is said:
                self._is_now(what.id, left_as_heard)

        readings = await answer_to(
            self._writer.readings(ToRead(said.language, said.said.voice, best_last, said.before)),
            self._clock,
            if_late=leaves_it_as_heard,
        )
        read = await what.heard.judged(readings, language=said.language) if readings else ()
        now = self._turns.get(what.id)
        if now is not said and now is not left_as_heard:
            return
        if readings == ():
            self._gone(what.id)
            return
        best_read = max(read, key=_worth_as_read, default=hearings[0])
        best = best_read if _worth_as_read(best_read) >= hearings[0].fit else hearings[0]
        as_read = replace(
            said,
            said=replace(said.said, words=best.words),
            or_perhaps=_or_perhaps(best, _fittest_first([*read, *hearings])),
            sure=_is_sure(best),
            may_change=False,
        )
        self._is_now(what.id, as_read)

    def _before(self, turn: int) -> tuple[Said, ...]:
        before = sorted((other, said.said.words) for other, said in self._all_settled() if other < turn)
        return tuple(Said(self._voices.who_said(other), words) for other, words in before[-TURNS_BEFORE:])

    def _all_settled(self) -> list[tuple[int, Settled]]:
        return [(turn, said) for turn, said in self._turns.items() if isinstance(said, Settled)]


def _fittest_first(made_out: Sequence[HeardAs]) -> Sequence[HeardAs]:
    return sorted(made_out, key=lambda each: -each.fit)


def _or_perhaps(best: HeardAs, made_out: Sequence[HeardAs]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(each.words for each in made_out if each.words != best.words))


def _is_sure(best: HeardAs) -> bool:
    return best.fit >= _IN_DOUBT_PER_LETTER * len(letters(best.words))


def _worth_as_read(reading: HeardAs) -> float:
    return reading.fit + _A_READING_GAINS_PER_LETTER * len(letters(reading.words))
