from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from functools import cached_property, partial

import numpy as np

from voicewell.session.asks import Asks
from voicewell.session.hearing import CarriesOn, LivePhrase, PhraseGone, SettledPhrase
from voicewell.session.ids import PhraseId, TurnId, VoiceNumber
from voicewell.session.listener import HeardAs
from voicewell.session.spoken_language import (
    Misfits,
    are_in_other_languages,
    likeliest_language,
    misfits_of,
    together,
)
from voicewell.session.spoken_words import ends_a_sentence, letters, shared_out
from voicewell.session.voices import Voices
from voicewell.session.writer import Said, ToRead
from voicewell.shared.languages import LanguageCode
from voicewell.shared.voiceprints import direction

__all__ = ["TURNS_BEFORE", "Settled", "TurnNow", "Turns"]

TURNS_BEFORE = 12
_A_READING_GAINS_PER_LETTER = 1.0
_IN_DOUBT_PER_LETTER = -1.0
_LONG_SECONDS = 8.0
_VERY_LONG_SECONDS = 20.0
_REAL_PAUSE_SECONDS = 0.5


@dataclass(frozen=True)
class Settled:
    language: LanguageCode
    said: Said
    phrases: Mapping[PhraseId, str]
    or_perhaps: tuple[str, ...]
    before: tuple[Said, ...]
    sure: bool
    may_change: bool
    start: datetime
    end: datetime
    misfits: Misfits

    def same_words_as(self, other: "Settled") -> bool:
        return self.language == other.language and self.letters == other.letters

    @cached_property
    def letters(self) -> str:
        return letters(self.said.words)

    def said_since(self, earlier: "Settled") -> str | None:
        if self.language != earlier.language or self.phrases.keys().isdisjoint(earlier.phrases):
            return None
        return " ".join(words for phrase, words in self.phrases.items() if phrase not in earlier.phrases)

    def goes_on_from(self, earlier: "Settled") -> bool:
        return self.language == earlier.language and all(
            letters(words) == letters(self.phrases.get(phrase, "")) for phrase, words in earlier.phrases.items()
        )


@dataclass(frozen=True)
class TurnNow:
    settled: Settled | None
    being_said: str

    @property
    def may_change(self) -> bool:
        return bool(self.being_said) or self.settled is None or self.settled.may_change


@dataclass(frozen=True)
class _Chosen:
    language: LanguageCode
    words: str
    or_perhaps: tuple[str, ...]
    sure: bool
    may_change: bool
    read_with: PhraseId | None


@dataclass(frozen=True)
class _Live:
    turn: TurnId
    heard: LivePhrase


@dataclass(frozen=True)
class _Phrase:
    turn: TurnId
    seconds_alone: float
    voiceprint: tuple[float, ...]
    hearings: Sequence[HeardAs]
    misfits: Misfits
    chosen: _Chosen
    start: datetime
    end: datetime


@dataclass(frozen=True)
class _Choice:
    phrase: SettledPhrase
    hearings: Sequence[HeardAs]
    earlier: Mapping[PhraseId, str]


class Turns:
    def __init__(self, asks: Asks, voices: Voices, *, tell: Callable[[TurnId], None]) -> None:
        self._asks = asks
        self._voices = voices
        self._tell = tell
        self._phrases: dict[PhraseId, _Live | _Phrase] = {}
        self._gone: dict[PhraseId, CarriesOn | None] = {}
        self._choosing: dict[PhraseId, _Choice] = {}
        self._begun: dict[PhraseId, TurnId] = {}
        self._turns: dict[TurnId, TurnNow] = {}

    def now(self, turn: TurnId) -> TurnNow | None:
        return self._turns.get(turn)

    def is_shown(self, phrase: PhraseId) -> bool:
        return phrase in self._phrases

    def in_order(self, turns: Container[TurnId]) -> Sequence[TurnId]:
        return [turn for turn in self._turns if turn in turns]

    def still_changing(self) -> Sequence[TurnId]:
        return [turn for turn, now in self._turns.items() if now.may_change]

    def heard(self, what: LivePhrase | SettledPhrase | PhraseGone) -> None:
        match what:
            case PhraseGone(phrase, carried_on):
                self._goes(phrase, carried_on)
            case LivePhrase():
                self._is_being_said(what)
            case SettledPhrase():
                self._settles(what)

    def _goes(self, phrase: PhraseId, carried_on: CarriesOn | None) -> None:
        self._gone[phrase] = carried_on
        self._choosing.pop(phrase, None)
        if (was := self._phrases.pop(phrase, None)) is not None:
            self._sounds_like(was.turn)
            self._look_again(was.turn)

    def _is_being_said(self, what: LivePhrase) -> None:
        self._gone.pop(what.id, None)
        self._put_live(what.id, _Live(self._turn_of(what), what))

    def _put_live(self, phrase: PhraseId, live: _Live) -> None:
        if not self._settled_in(live.turn):
            self._voices.heard(live.turn, live.heard.heard.voiceprint, live.heard.seconds_alone, settled=False)
        was = self._phrases.get(phrase)
        self._phrases[phrase] = live
        self._look_again(live.turn)
        if was is not None and was.turn != live.turn:
            self._look_again(was.turn)

    def _sounds_like(self, turn: TurnId) -> None:
        if phrases := [said for _, said in self._settled_in(turn)]:
            seconds = np.array([phrase.seconds_alone for phrase in phrases])
            sound = direction(seconds @ np.array([phrase.voiceprint for phrase in phrases]))
            self._voices.heard(turn, tuple(sound.tolist()), float(seconds.sum()), settled=True)

    def _settled_in(self, turn: TurnId) -> Sequence[tuple[PhraseId, _Phrase]]:
        return [
            (phrase, said)
            for phrase, said in sorted(self._phrases.items(), key=lambda each: each[0])
            if isinstance(said, _Phrase) and said.turn == turn
        ]

    def _turn_of(self, what: LivePhrase | SettledPhrase) -> TurnId:
        carries_on = what.carries_on
        while carries_on is not None and carries_on.after in self._gone:
            carries_on = self._gone[carries_on.after]
        before = None if carries_on is None else self._phrases.get(carries_on.after)
        if (
            carries_on is not None
            and before is not None
            and not self._ended_with(before, before=what, pause=carries_on.pause)
        ):
            return before.turn
        if before is None and (already := self._phrases.get(what.id)) is not None:
            return already.turn
        return self._begun_by(what.id)

    def _begun_by(self, phrase: PhraseId) -> TurnId:
        return self._begun.setdefault(phrase, TurnId(len(self._begun) + 1))

    def _ended_with(self, last: _Live | _Phrase, *, before: LivePhrase | SettledPhrase, pause: float) -> bool:
        if isinstance(last, _Live) or (last.chosen.may_change and isinstance(before, LivePhrase)):
            return False
        turn = self._turns[last.turn].settled
        assert turn is not None, "a Turn stands once one of its Phrases has settled"
        seconds, is_a_real_pause = (turn.end - turn.start).total_seconds(), pause >= _REAL_PAUSE_SECONDS
        may_be_over = pause > 0 if last.chosen.read_with is None else ends_a_sentence(last.chosen.words)
        if seconds >= _VERY_LONG_SECONDS:
            return is_a_real_pause or may_be_over
        return seconds >= _LONG_SECONDS and is_a_real_pause and may_be_over

    def _look_again(self, turn: TurnId) -> None:
        settled = self._settled_in(turn)
        live = [said.heard for said in self._phrases.values() if isinstance(said, _Live) and said.turn == turn]
        if not settled and not live:
            self._turns.pop(turn, None)
            self._voices.gone(turn)
            self._tell(turn)
            return
        self._turns[turn] = TurnNow(
            self._as_one(turn, settled) if settled else None, " ".join(each.heard.words for each in live)
        )
        self._tell(turn)

    def _as_one(self, turn: TurnId, settled: Sequence[tuple[PhraseId, _Phrase]]) -> Settled:
        phrases = [phrase for _, phrase in settled]
        chosen = [phrase.chosen for phrase in phrases]
        words = {phrase: said.chosen.words for phrase, said in settled}
        return Settled(
            chosen[0].language,
            Said(self._voices.who_said(turn), " ".join(words.values())),
            words,
            tuple(
                " ".join([*list(words.values())[:place], other, *list(words.values())[place + 1 :]])
                for place, each in enumerate(chosen)
                for other in each.or_perhaps
            ),
            self._before(turn),
            sure=all(each.sure for each in chosen),
            may_change=any(each.may_change for each in chosen),
            start=phrases[0].start,
            end=phrases[-1].end,
            misfits=together([phrase.misfits for phrase in phrases]),
        )

    def _settles(self, what: SettledPhrase) -> None:
        self._gone.pop(what.id, None)
        heard, was = what.heard, self._phrases.get(what.id)
        hearings = _fittest_first(heard.hearings)
        misfits, turn = misfits_of(hearings), self._turn_of(what)
        so_far = [said.misfits for _, said in self._settled_in(turn)]
        if so_far and are_in_other_languages(misfits, together(so_far)):
            turn = self._begun_by(what.id)
        self._phrases[what.id] = _Phrase(
            turn,
            what.seconds_alone,
            heard.voiceprint,
            hearings,
            misfits,
            _as_heard(hearings, language=hearings[0].language, may_change=False),
            what.start,
            what.end,
        )
        self._sounds_like(turn)
        phrases = self._settled_in(turn)
        language = likeliest_language(
            together([said.misfits for _, said in phrases]),
            habits=self._habits_of(self._voices.who_said(turn), before=turn),
        )
        for phrase, said in phrases:
            is_newest = phrase == what.id
            if is_newest or said.chosen.language != language:
                self._choosing.pop(phrase, None)
                may_change = is_newest and self._asks.writer is not None
                chosen = _as_heard(_in(language, said.hearings), language=language, may_change=may_change)
                self._phrases[phrase] = replace(said, chosen=chosen)
        self._look_again(turn)
        if was is not None and was.turn != turn:
            self._look_again(was.turn)
        others = [(phrase, said) for phrase, said in self._settled_in(turn) if phrase < what.id]
        self._ask_what_was_said(
            _Choice(what, _in(language, hearings), {phrase: said.chosen.words for phrase, said in others}),
            turn=turn,
            language=language,
        )

    def _ask_what_was_said(self, choice: _Choice, *, turn: TurnId, language: LanguageCode) -> None:
        writer = self._asks.writer
        if writer is None:
            self._place_what_follows(turn)
            return
        self._choosing[choice.phrase.id] = choice
        best_last = tuple(
            dict.fromkeys(" ".join([*choice.earlier.values(), each.words]) for each in reversed(choice.hearings))
        )
        writer.readings(
            ToRead(language, self._voices.who_said(turn), best_last, self._before(turn)),
            partial(self._suggested, choice),
            if_late=partial(self._left_as_heard, choice),
        )

    def _habits_of(self, voice: VoiceNumber | None, *, before: TurnId) -> Misfits:
        return together(
            [
                now.settled.misfits
                for turn, now in self._turns.items()
                if turn != before and now.settled is not None and self._voices.who_said(turn) == voice
            ]
        )

    def _left_as_heard(self, choice: _Choice) -> None:
        said = self._still_open(choice)
        if said is not None:
            self._now_chosen(choice, said, replace(said.chosen, may_change=False))

    def _still_open(self, choice: _Choice) -> _Phrase | None:
        said = self._phrases.get(choice.phrase.id)
        return said if self._choosing.get(choice.phrase.id) is choice and isinstance(said, _Phrase) else None

    def _now_chosen(self, choice: _Choice, said: _Phrase, chosen: _Chosen) -> None:
        self._phrases[choice.phrase.id] = replace(said, chosen=chosen)
        self._look_again(said.turn)
        self._place_what_follows(said.turn)

    def _place_what_follows(self, turn: TurnId) -> None:
        for phrase, said in list(self._phrases.items()):
            if isinstance(said, _Live) and said.turn == turn and (now := self._turn_of(said.heard)) != turn:
                self._put_live(phrase, replace(said, turn=now))

    def _suggested(self, choice: _Choice, readings: tuple[str, ...] | None) -> None:
        said = self._still_open(choice)
        if said is None:
            return
        among = [*choice.earlier.values(), choice.hearings[0].words]
        shared = [words for reading in readings or () if (words := shared_out(reading, among)) is not None]
        newest = [*dict.fromkeys(words[-1] for words in shared if words[-1])]
        if newest:
            then = partial(self._decided, choice, shared)
            self._asks.judged(choice.phrase.heard, newest, language=said.chosen.language, then=then)
        elif shared or readings == ():
            self._write_alike(choice, shared[0] if shared else ())
            self._goes(choice.phrase.id, choice.phrase.carries_on)
        else:
            self._decided(choice, (), None)

    def _decided(self, choice: _Choice, shared: Sequence[Sequence[str]], read: Sequence[HeardAs] | None) -> None:
        said, hearings = self._still_open(choice), choice.hearings
        if said is None:
            return
        best_read = max(read or (), key=_worth_as_read, default=hearings[0])
        best = best_read if _worth_as_read(best_read) >= hearings[0].fit else hearings[0]
        is_read_later = said.chosen.read_with is not None and letters(said.chosen.words) == letters(best.words)
        chosen = _Chosen(
            said.chosen.language,
            said.chosen.words if is_read_later else best.words,
            _or_perhaps(best, _fittest_first([*(read or ()), *hearings])),
            sure=_is_sure(best),
            may_change=False,
            read_with=said.chosen.read_with if is_read_later else None if best is hearings[0] else choice.phrase.id,
        )
        del self._choosing[choice.phrase.id]
        written = next((words for words in shared if words[-1] == best.words), ())
        self._write_alike(choice, written)
        self._now_chosen(choice, said, chosen)

    def _write_alike(self, choice: _Choice, written: Sequence[str]) -> None:
        for phrase, words in zip(choice.earlier, written, strict=False):
            said = self._phrases.get(phrase)
            if not isinstance(said, _Phrase) or letters(words) != letters(said.chosen.words):
                continue
            if said.chosen.read_with is None or said.chosen.read_with < choice.phrase.id:
                chosen = replace(said.chosen, words=words, read_with=choice.phrase.id)
                self._phrases[phrase] = replace(said, chosen=chosen)

    def _before(self, turn: TurnId) -> tuple[Said, ...]:
        before = sorted(
            (other, now.settled.said.words)
            for other, now in self._turns.items()
            if other < turn and now.settled is not None
        )
        return tuple(Said(self._voices.who_said(other), words) for other, words in before[-TURNS_BEFORE:])


def _fittest_first(made_out: Sequence[HeardAs]) -> Sequence[HeardAs]:
    return sorted(made_out, key=lambda each: -each.fit)


def _as_heard(hearings: Sequence[HeardAs], *, language: LanguageCode, may_change: bool) -> _Chosen:
    best = hearings[0]
    return _Chosen(language, best.words, _or_perhaps(best, hearings), _is_sure(best), may_change, read_with=None)


def _in(language: LanguageCode, fittest_first: Sequence[HeardAs]) -> Sequence[HeardAs]:
    return [each for each in fittest_first if each.language == language] or fittest_first


def _or_perhaps(best: HeardAs, made_out: Sequence[HeardAs]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(each.words for each in made_out if each.words != best.words))


def _is_sure(best: HeardAs) -> bool:
    return best.fit >= _IN_DOUBT_PER_LETTER * len(letters(best.words))


def _worth_as_read(reading: HeardAs) -> float:
    return reading.fit + _A_READING_GAINS_PER_LETTER * len(letters(reading.words))
