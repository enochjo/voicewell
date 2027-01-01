from collections.abc import Callable, Container, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from datetime import datetime
from functools import cached_property, partial

import numpy as np

from voicewell.session.asks import Asks
from voicewell.session.hearing import LivePhrase, PhraseGone, SettledPhrase
from voicewell.session.ids import PhraseId, TurnId, VoiceNumber
from voicewell.session.listener import HeardAs
from voicewell.session.phrases import Chosen, Phrase, as_heard, fittest_first, heard_in, is_sure, or_perhaps
from voicewell.session.phrases_in_turns import PhrasesInTurns
from voicewell.session.spoken_language import (
    Misfits,
    likeliest_language,
    together,
)
from voicewell.session.spoken_words import letters, shared_out
from voicewell.session.voices import Voices
from voicewell.session.writer import Said, ToRead
from voicewell.shared.languages import SpokenLanguage
from voicewell.shared.voiceprints import direction

__all__ = ["TURNS_BEFORE", "Settled", "TurnNow", "Turns"]

TURNS_BEFORE = 12
_A_READING_GAINS_PER_LETTER = 1.0


@dataclass(frozen=True)
class Settled:
    language: SpokenLanguage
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

    def keeps_some_of(self, earlier: "Settled") -> bool:
        return self.language == earlier.language and any(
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
class _Choice:
    phrase: SettledPhrase
    language: SpokenLanguage
    hearings: Sequence[HeardAs]
    earlier: Mapping[PhraseId, str]


@dataclass(frozen=True)
class _Choosing:
    choice: _Choice
    withdraw: Callable[[], object]
    is_late: bool


class Turns:
    def __init__(self, asks: Asks, voices: Voices, *, tell: Callable[[TurnId], None]) -> None:
        self._asks = asks
        self._voices = voices
        self._tell = tell
        self._phrases = PhrasesInTurns()
        self._choosing: dict[PhraseId, _Choosing] = {}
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
            case PhraseGone():
                self._follow(self._phrases.goes(what))
            case LivePhrase():
                self._follow(self._phrases.is_said(what))
            case SettledPhrase():
                self._settles(what)

    def _follow(self, changed: AbstractSet[TurnId]) -> None:
        for phrase, choosing in list(self._choosing.items()):
            if self._still_open(choosing.choice) is None:
                self._choose_no_more(phrase)
        self._hear_who_says(changed)
        for turn in sorted(changed):
            self._look_again(turn)

    def _hear_who_says(self, changed: AbstractSet[TurnId]) -> None:
        for turn in sorted(changed):
            if settled := [said.heard for said in self._phrases.settled_in(turn)]:
                seconds = np.array([phrase.seconds_alone for phrase in settled])
                sound = direction(seconds @ np.array([phrase.heard.voiceprint for phrase in settled]))
                self._voices.heard(turn, tuple(sound.tolist()), float(seconds.sum()), settled=True)
            elif live := self._phrases.live_in(turn):
                self._voices.heard(turn, live[-1].heard.voiceprint, live[-1].seconds_alone, settled=False)
            else:
                self._voices.gone(turn)

    def _look_again(self, turn: TurnId) -> None:
        settled, live = self._phrases.settled_in(turn), self._phrases.live_in(turn)
        if settled or live:
            being_said = " ".join(each.heard.words for each in live)
            self._turns[turn] = TurnNow(self._as_one(turn, settled) if settled else None, being_said)
        else:
            self._turns.pop(turn, None)
        self._tell(turn)

    def _as_one(self, turn: TurnId, phrases: Sequence[Phrase]) -> Settled:
        chosen = [phrase.chosen for phrase in phrases]
        words = {phrase.heard.id: phrase.chosen.words for phrase in phrases}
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
            start=phrases[0].heard.start,
            end=phrases[-1].heard.end,
            misfits=together([phrase.misfits for phrase in phrases]),
        )

    def _settles(self, what: SettledPhrase) -> None:
        changed = self._phrases.settles(what, may_change=self._asks.writer is not None)
        self._hear_who_says(changed)
        said = self._phrases.settled(what.id)
        assert said is not None, "it has just settled"
        turn, in_turn = said.turn, self._phrases.settled_in(said.turn)
        language = likeliest_language(
            together([each.misfits for each in in_turn]),
            habits=self._habits_of(self._voices.who_said(turn), leaving_out=turn),
        )
        for each in in_turn:
            if each.chosen.language != language:
                may_change = each is said and said.chosen.may_change
                chosen = as_heard(heard_in(language, each.hearings), language=language, may_change=may_change)
                changed |= self._phrases.is_reworded(each.heard.id, chosen)
        self._follow(changed)
        earlier = {
            each.heard.id: each.chosen.words for each in self._phrases.settled_in(turn) if each.heard.id < what.id
        }
        self._ask_what_was_said(_Choice(what, language, heard_in(language, said.hearings), earlier), turn=turn)

    def _ask_what_was_said(self, choice: _Choice, *, turn: TurnId) -> None:
        writer = self._asks.writer
        if writer is None:
            return
        best_last = tuple(
            dict.fromkeys(" ".join([*choice.earlier.values(), each.words]) for each in reversed(choice.hearings))
        )
        for phrase in choice.earlier:
            if (choosing := self._choosing.get(phrase)) is not None and choosing.is_late:
                self._choose_no_more(phrase)
        withdraw = writer.readings(
            ToRead(choice.language, self._voices.who_said(turn), best_last, self._before(turn)),
            partial(self._suggested, choice),
            if_late=partial(self._left_as_heard, choice),
        )
        self._choosing[choice.phrase.id] = _Choosing(choice, withdraw, is_late=False)

    def _choose_no_more(self, phrase: PhraseId) -> None:
        if (choosing := self._choosing.pop(phrase, None)) is not None:
            choosing.withdraw()

    def _habits_of(self, voice: VoiceNumber | None, *, leaving_out: TurnId) -> Misfits:
        return together(
            [
                now.settled.misfits
                for turn, now in self._turns.items()
                if turn != leaving_out and now.settled is not None and self._voices.who_said(turn) == voice
            ]
        )

    def _left_as_heard(self, choice: _Choice) -> None:
        said = self._still_open(choice)
        if said is not None:
            self._choosing[choice.phrase.id] = replace(self._choosing[choice.phrase.id], is_late=True)
            self._follow(self._phrases.is_decided(choice.phrase.id, replace(said.chosen, may_change=False)))

    def _still_open(self, choice: _Choice) -> Phrase | None:
        said, choosing = self._phrases.settled(choice.phrase.id), self._choosing.get(choice.phrase.id)
        is_open = choosing is not None and choosing.choice is choice
        is_as_asked = said is not None and said.heard is choice.phrase and said.chosen.language == choice.language
        return said if is_open and is_as_asked else None

    def _suggested(self, choice: _Choice, readings: tuple[str, ...] | None) -> None:
        said = self._still_open(choice)
        if said is None:
            return
        among = [*choice.earlier.values(), choice.hearings[0].words]
        shared = [words for reading in readings or () if (words := shared_out(reading, among)) is not None]
        newest = [*dict.fromkeys(words[-1] for words in shared if words[-1])]
        self._choosing[choice.phrase.id] = replace(self._choosing[choice.phrase.id], is_late=False)
        if newest:
            then = partial(self._decided, choice, shared)
            self._asks.judged(choice.phrase.heard, newest, language=choice.language, then=then)
        elif readings == ():
            self._follow(self._phrases.goes(PhraseGone(choice.phrase.id, choice.phrase.carries_on)))
        else:
            self._decided(choice, (), None)

    def _decided(self, choice: _Choice, shared: Sequence[Sequence[str]], read: Sequence[HeardAs] | None) -> None:
        said, hearings = self._still_open(choice), choice.hearings
        if said is None:
            return
        best_read = max(read or (), key=_worth_as_read, default=hearings[0])
        best = best_read if _worth_as_read(best_read) >= hearings[0].fit else hearings[0]
        words, read_with = best.words, None if best is hearings[0] else choice.phrase.id
        if said.chosen.read_with is not None and letters(said.chosen.words) == letters(best.words):
            words, read_with = said.chosen.words, said.chosen.read_with
        chosen = Chosen(
            said.chosen.language,
            words,
            or_perhaps(best, fittest_first([*(read or ()), *hearings])),
            sure=is_sure(best),
            may_change=False,
            read_with=read_with,
        )
        del self._choosing[choice.phrase.id]
        written = next((words for words in shared if words[-1] == best.words), ())
        self._follow(
            self._write_alike(choice, written, turn=said.turn) | self._phrases.is_decided(choice.phrase.id, chosen)
        )

    def _write_alike(self, choice: _Choice, written: Sequence[str], *, turn: TurnId) -> AbstractSet[TurnId]:
        changed: AbstractSet[TurnId] = frozenset()
        for phrase, words in zip(choice.earlier, written, strict=False):
            said = self._phrases.settled(phrase)
            if said is not None and said.turn == turn:
                changed |= self._phrases.is_reworded(phrase, said.chosen.written_as(words, read_with=choice.phrase.id))
        return changed

    def _before(self, turn: TurnId) -> tuple[Said, ...]:
        before = sorted(
            (other, now.settled.said.words)
            for other, now in self._turns.items()
            if other < turn and now.settled is not None
        )
        return tuple(Said(self._voices.who_said(other), words) for other, words in before[-TURNS_BEFORE:])


def _worth_as_read(reading: HeardAs) -> float:
    return reading.fit + _A_READING_GAINS_PER_LETTER * len(letters(reading.words))
