from collections import Counter
from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from functools import cached_property, partial

from voicewell.session.asks import Asks
from voicewell.session.hearing import LiveTurn, SettledTurn, TurnGone
from voicewell.session.ids import TurnId
from voicewell.session.listener import Heard, HeardAs
from voicewell.session.spoken_words import letters
from voicewell.session.voices import Voices
from voicewell.session.writer import Said, ToRead
from voicewell.shared.languages import LanguageCode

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
    language: LanguageCode
    said: Said
    or_perhaps: tuple[str, ...]
    before: tuple[Said, ...]
    sure: bool
    may_change: bool
    start: datetime
    end: datetime
    fits: Mapping[LanguageCode, float]

    def same_words_as(self, other: "Settled") -> bool:
        return self.language == other.language and self.letters == other.letters

    @cached_property
    def letters(self) -> str:
        return letters(self.said.words)


@dataclass(frozen=True)
class _Choice:
    turn: TurnId
    heard: Heard
    said: Settled
    hearings: Sequence[HeardAs]


class Turns:
    def __init__(self, asks: Asks, voices: Voices, *, tell: Callable[[TurnId], None]) -> None:
        self._asks = asks
        self._voices = voices
        self._tell = tell
        self._turns: dict[TurnId, StillSaid | Settled] = {}
        self._choosing: dict[TurnId, _Choice] = {}

    def now(self, turn: TurnId) -> StillSaid | Settled | None:
        return self._turns.get(turn)

    def in_order(self, turns: Container[TurnId]) -> Sequence[TurnId]:
        return [turn for turn in self._turns if turn in turns]

    def still_changing(self) -> Sequence[TurnId]:
        return [turn for turn, now in self._turns.items() if isinstance(now, StillSaid) or now.may_change]

    def heard(self, what: LiveTurn | SettledTurn | TurnGone) -> None:
        match what:
            case TurnGone(turn):
                self._gone(turn)
            case LiveTurn(turn, seconds, heard):
                self._choosing.pop(turn, None)
                self._voices.heard(turn, heard.voiceprint, seconds, settled=False)
                self._is_now(turn, StillSaid(heard.words))
            case SettledTurn(turn, seconds, heard):
                self._voices.heard(turn, heard.voiceprint, seconds, settled=True)
                self._settled(what)

    def _gone(self, turn: TurnId) -> None:
        self._turns.pop(turn, None)
        self._choosing.pop(turn, None)
        self._voices.gone(turn)
        self._tell(turn)

    def _is_now(self, turn: TurnId, now: StillSaid | Settled) -> None:
        self._turns[turn] = now
        self._tell(turn)

    def _settled(self, what: SettledTurn) -> None:
        fits: dict[LanguageCode, float] = {}
        for each in _fittest_first(what.heard.hearings):
            fits.setdefault(each.language, each.fit)
        language = self._likeliest_language(what.id, fits)
        hearings = _fittest_first([each for each in what.heard.hearings if each.language == language])
        writer = self._asks.writer
        said = Settled(
            language,
            Said(self._voices.who_said(what.id), hearings[0].words),
            _or_perhaps(hearings[0], hearings),
            self._before(what.id),
            _is_sure(hearings[0]),
            may_change=writer is not None,
            start=what.start,
            end=what.end,
            fits=fits,
        )
        self._is_now(what.id, said)
        if writer is None:
            return
        choice = self._choosing[what.id] = _Choice(what.id, what.heard, said, hearings)
        best_last = tuple(dict.fromkeys(each.words for each in reversed(hearings)))
        writer.readings(
            ToRead(language, said.said.voice, best_last, said.before),
            partial(self._suggested, choice),
            if_late=partial(self._left_as_heard, choice),
        )

    def _likeliest_language(self, turn: TurnId, fits: Mapping[LanguageCode, float]) -> LanguageCode:
        habits, voice = Counter[str](), self._voices.who_said(turn)
        for other, said in self._all_settled():
            if other != turn and self._voices.who_said(other) == voice:
                best = max(said.fits.values())
                habits.update({language: said.fits.get(language, best - _MOST_HABIT) - best for language in fits})
        strongest = max(habits.values(), default=0.0)
        return max(fits, key=lambda each: fits[each] + max(habits[each] - strongest, -_MOST_HABIT))

    def _left_as_heard(self, choice: _Choice) -> None:
        if self._choosing.get(choice.turn) is choice:
            self._is_now(choice.turn, replace(choice.said, may_change=False))

    def _suggested(self, choice: _Choice, readings: tuple[str, ...] | None) -> None:
        if self._choosing.get(choice.turn) is not choice:
            return
        if readings is None:
            self._chosen(choice, None)
        elif readings:
            self._asks.judged(choice.heard, readings, language=choice.said.language, then=partial(self._chosen, choice))
        else:
            self._gone(choice.turn)

    def _chosen(self, choice: _Choice, read: Sequence[HeardAs] | None) -> None:
        said, hearings = choice.said, choice.hearings
        if self._choosing.get(choice.turn) is not choice:
            return
        best_read = max(read or (), key=_worth_as_read, default=hearings[0])
        best = best_read if _worth_as_read(best_read) >= hearings[0].fit else hearings[0]
        now = replace(
            said,
            said=replace(said.said, words=best.words),
            or_perhaps=_or_perhaps(best, _fittest_first([*(read or ()), *hearings])),
            sure=_is_sure(best),
            may_change=False,
        )
        del self._choosing[choice.turn]
        self._is_now(choice.turn, now)

    def _before(self, turn: TurnId) -> tuple[Said, ...]:
        before = sorted((other, said.said.words) for other, said in self._all_settled() if other < turn)
        return tuple(Said(self._voices.who_said(other), words) for other, words in before[-TURNS_BEFORE:])

    def _all_settled(self) -> list[tuple[TurnId, Settled]]:
        return [(turn, said) for turn, said in self._turns.items() if isinstance(said, Settled)]


def _fittest_first(made_out: Sequence[HeardAs]) -> Sequence[HeardAs]:
    return sorted(made_out, key=lambda each: -each.fit)


def _or_perhaps(best: HeardAs, made_out: Sequence[HeardAs]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(each.words for each in made_out if each.words != best.words))


def _is_sure(best: HeardAs) -> bool:
    return best.fit >= _IN_DOUBT_PER_LETTER * len(letters(best.words))


def _worth_as_read(reading: HeardAs) -> float:
    return reading.fit + _A_READING_GAINS_PER_LETTER * len(letters(reading.words))
