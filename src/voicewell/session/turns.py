from collections import Counter
from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import partial

from voicewell.session.asks import Asks
from voicewell.session.hearing import LiveTurn, SettledTurn, TurnGone
from voicewell.session.ids import TurnId
from voicewell.session.listener import Heard, HeardAs
from voicewell.session.spoken_words import letters
from voicewell.session.turn_life import (
    GoesAway,
    GoesOn,
    Pauses,
    ReadAs,
    ReadAsNothing,
    ReadFailed,
    ReadLate,
    Sentence,
    TurnHappening,
    TurnNow,
    after,
    may_still_change,
    sentence_of,
)
from voicewell.session.voices import Voices
from voicewell.session.writer import Said, ToRead
from voicewell.shared.languages import Language
from voicewell.shared.tasks import Failed

__all__ = ["TURNS_BEFORE", "Turns"]

TURNS_BEFORE = 12
_MOST_HABIT = 50.0
_A_READING_GAINS_PER_LETTER = 1.0
_IN_DOUBT_PER_LETTER = -1.0


@dataclass(frozen=True)
class _Choice:
    turn: TurnId
    heard: Heard
    sentence: Sentence
    hearings: Sequence[HeardAs]


class Turns:
    def __init__(self, asks: Asks, voices: Voices, *, tell: Callable[[TurnId], None]) -> None:
        self._asks = asks
        self._voices = voices
        self._tell = tell
        self._turns: dict[TurnId, TurnNow] = {}

    def now(self, turn: TurnId) -> TurnNow | None:
        return self._turns.get(turn)

    def in_order(self, turns: Container[TurnId]) -> Sequence[TurnId]:
        return [turn for turn in self._turns if turn in turns]

    def still_changing(self) -> Sequence[TurnId]:
        return [turn for turn, now in self._turns.items() if may_still_change(now)]

    def heard(self, what: LiveTurn | SettledTurn | TurnGone) -> None:
        match what:
            case TurnGone(turn):
                self._happens(turn, GoesAway())
            case LiveTurn(turn, seconds, heard):
                self._voices.heard_so_far(turn, heard.voiceprint, seconds)
                self._happens(turn, GoesOn(heard.words))
            case SettledTurn(turn, seconds, heard):
                self._voices.heard_whole(turn, heard.voiceprint, seconds)
                self._pauses(what)

    def _happens(self, turn: TurnId, happened: TurnHappening) -> None:
        before = self._turns.get(turn)
        now = after(before, happened)
        if now is before:
            return
        if now is None:
            del self._turns[turn]
            self._voices.gone(turn)
        else:
            self._turns[turn] = now
        self._tell(turn)

    def _pauses(self, what: SettledTurn) -> None:
        fits: dict[Language, float] = {}
        for each in _fittest_first(what.heard.hearings):
            fits.setdefault(each.language, each.fit)
        language = self._likeliest_language(what.id, fits)
        hearings = _fittest_first([each for each in what.heard.hearings if each.language == language])
        sentence = Sentence(
            language,
            Said(self._voices.who_said(what.id), hearings[0].words),
            _or_perhaps(hearings[0], hearings),
            self._before(what.id),
            in_doubt=_in_doubt(hearings[0]),
            start=what.start,
            end=what.end,
            fits=fits,
        )
        self._happens(what.id, Pauses(sentence))
        choice = _Choice(what.id, what.heard, sentence, hearings)
        best_last = tuple(dict.fromkeys(each.words for each in reversed(hearings)))
        self._asks.readings(
            ToRead(language, sentence.said.voice, best_last, sentence.before),
            partial(self._suggested, choice),
            if_late=partial(self._happens, what.id, ReadLate(sentence)),
        )

    def _likeliest_language(self, turn: TurnId, fits: Mapping[Language, float]) -> Language:
        habits, voice = Counter[Language](), self._voices.who_said(turn)
        for other, sentence in self._sentences():
            if other != turn and self._voices.who_said(other) == voice:
                best = max(sentence.fits.values())
                habits.update({language: sentence.fits.get(language, best - _MOST_HABIT) - best for language in fits})
        strongest = max(habits.values(), default=0.0)
        return max(fits, key=lambda each: fits[each] + max(habits[each] - strongest, -_MOST_HABIT))

    def _suggested(self, choice: _Choice, readings: tuple[str, ...] | Failed) -> None:
        if isinstance(readings, Failed):
            self._chosen(choice, readings)
        elif not readings:
            self._happens(choice.turn, ReadAsNothing(choice.sentence))
        elif sentence_of(self._turns.get(choice.turn)) is choice.sentence:
            language = choice.sentence.language
            self._asks.judged(choice.heard, readings, language=language, then=partial(self._chosen, choice))

    def _chosen(self, choice: _Choice, read: Sequence[HeardAs] | Failed) -> None:
        sentence, hearings = choice.sentence, choice.hearings
        if isinstance(read, Failed):
            self._happens(choice.turn, ReadFailed(sentence))
            return
        best_read = max(read, key=_worth_as_read, default=hearings[0])
        best = best_read if _worth_as_read(best_read) >= hearings[0].fit else hearings[0]
        chosen = replace(
            sentence,
            said=replace(sentence.said, words=best.words),
            or_perhaps=_or_perhaps(best, _fittest_first([*read, *hearings])),
            in_doubt=_in_doubt(best),
        )
        self._happens(choice.turn, ReadAs(sentence, chosen))

    def _before(self, turn: TurnId) -> tuple[Said, ...]:
        before = sorted((other, sentence.said.words) for other, sentence in self._sentences() if other < turn)
        return tuple(Said(self._voices.who_said(other), words) for other, words in before[-TURNS_BEFORE:])

    def _sentences(self) -> list[tuple[TurnId, Sentence]]:
        return [(turn, said) for turn, now in self._turns.items() if (said := sentence_of(now)) is not None]


def _fittest_first(made_out: Sequence[HeardAs]) -> Sequence[HeardAs]:
    return sorted(made_out, key=lambda each: -each.fit)


def _or_perhaps(best: HeardAs, made_out: Sequence[HeardAs]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(each.words for each in made_out if each.words != best.words))


def _in_doubt(best: HeardAs) -> bool:
    return best.fit < _IN_DOUBT_PER_LETTER * len(letters(best.words))


def _worth_as_read(reading: HeardAs) -> float:
    return reading.fit + _A_READING_GAINS_PER_LETTER * len(letters(reading.words))
