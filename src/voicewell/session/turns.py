from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from functools import cached_property, partial

import numpy as np

from voicewell.session.asks import Asks
from voicewell.session.hearing import CarriesOn, LivePhrase, PhraseGone, SettledPhrase
from voicewell.session.ids import PhraseId, TurnId, VoiceNumber
from voicewell.session.listener import HeardAs
from voicewell.session.phrases import Chosen, Phrase, as_heard, fittest_first, heard_in, is_sure, or_perhaps
from voicewell.session.spoken_language import (
    Misfits,
    are_in_other_languages,
    likeliest_language,
    misfits_of,
    together,
)
from voicewell.session.spoken_words import letters, shared_out
from voicewell.session.turn_ends import End, ends_with_a_pause, longest_it_may_be
from voicewell.session.voices import Voices
from voicewell.session.writer import Said, ToRead
from voicewell.shared.languages import LanguageCode
from voicewell.shared.voiceprints import direction

__all__ = ["TURNS_BEFORE", "Settled", "TurnNow", "Turns"]

TURNS_BEFORE = 12
_A_READING_GAINS_PER_LETTER = 1.0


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
class _Live:
    turn: TurnId
    heard: LivePhrase


@dataclass(frozen=True)
class _Choice:
    phrase: SettledPhrase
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
        self._phrases: dict[PhraseId, _Live | Phrase] = {}
        self._gone: dict[PhraseId, CarriesOn | None] = {}
        self._choosing: dict[PhraseId, _Choosing] = {}
        self._begun: dict[tuple[PhraseId, str], TurnId] = {}
        self._ended_within: dict[TurnId, Phrase] = {}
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
        self._choose_no_more(phrase)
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
        if phrases := self._settled_in(turn):
            seconds = np.array([phrase.heard.seconds_alone for phrase in phrases])
            sound = direction(seconds @ np.array([phrase.heard.heard.voiceprint for phrase in phrases]))
            self._voices.heard(turn, tuple(sound.tolist()), float(seconds.sum()), settled=True)

    def _settled_in(self, turn: TurnId) -> Sequence[Phrase]:
        everywhere = (*self._phrases.values(), *self._ended_within.values())
        settled = [said for said in everywhere if isinstance(said, Phrase) and said.turn == turn]
        return sorted(settled, key=lambda said: said.heard.id)

    def _turn_of(self, what: LivePhrase | SettledPhrase) -> TurnId:
        carries_on = self._carried_on_by(what)
        last = None if carries_on is None else self._phrases.get(carries_on.after)
        if carries_on is None or last is None:
            already = self._phrases.get(what.id)
            return self._begun_by(what.id, after="") if already is None else already.turn
        if isinstance(last, _Live) or last.chosen.may_change:
            return last.turn
        if (end := self._end_of(last, carries_on.pause, then=what.id)) is None:
            return last.turn
        return self._ends(last.turn, end, then=what.id)

    def _carried_on_by(self, what: LivePhrase | SettledPhrase) -> CarriesOn | None:
        carries_on = what.carries_on
        while carries_on is not None and carries_on.after in self._gone:
            carries_on = self._gone[carries_on.after]
        return carries_on

    def _begun_by(self, phrase: PhraseId, *, after: str) -> TurnId:
        return self._begun.setdefault((phrase, after), TurnId(len(self._begun) + 1))

    def _end_of(self, last: Phrase, pause: float, *, then: PhraseId) -> End | None:
        so_far = [said for said in self._settled_in(last.turn) if said.heard.id <= last.heard.id]
        if ends_with_a_pause(so_far, pause=pause) and not self._was_answered(last.turn, already_with=then):
            return End(last.heard.id, last.chosen.words)
        return longest_it_may_be(so_far)

    def _was_answered(self, turn: TurnId, *, already_with: PhraseId) -> bool:
        said = self._phrases.get(already_with)
        return said is not None and said.turn == turn < max(self._turns)

    def _ends(self, turn: TurnId, end: End, *, then: PhraseId) -> TurnId:
        parted = self._phrases[end.phrase]
        assert isinstance(parted, Phrase), "a Turn ends in words that have settled"
        moved = [phrase for phrase, said in self._phrases.items() if said.turn == turn and phrase > end.phrase]
        if end.words == parted.chosen.words:
            goes_on_in = self._begun_by(min([then, *moved]), after="")
            if not moved:
                return goes_on_in
        else:
            goes_on_in = self._begun_by(end.phrase, after=end.words)
            self._choose_no_more(end.phrase)
            parts = parted.parted_after(end.words, goes_on_in=goes_on_in)
            self._ended_within[turn], self._phrases[end.phrase] = parts
        for phrase in moved:
            self._phrases[phrase] = replace(self._phrases[phrase], turn=goes_on_in)
        for each in (turn, goes_on_in):
            self._sounds_like(each)
            self._look_again(each)
        return goes_on_in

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
        self._gone.pop(what.id, None)
        hearings = fittest_first(what.heard.hearings)
        misfits, turn = misfits_of(hearings), self._turn_of(what)
        was = self._phrases.get(what.id)
        so_far = [said.misfits for said in self._settled_in(turn)]
        if so_far and are_in_other_languages(misfits, together(so_far)):
            turn = self._begun_by(what.id, after="")
        self._phrases[what.id] = Phrase(
            turn, what, hearings, misfits, as_heard(hearings, language=hearings[0].language, may_change=False)
        )
        self._sounds_like(turn)
        phrases = self._settled_in(turn)
        language = likeliest_language(
            together([said.misfits for said in phrases]),
            habits=self._habits_of(self._voices.who_said(turn), before=turn),
        )
        for said in phrases:
            is_newest = said.heard.id == what.id
            if is_newest or said.chosen.language != language:
                self._choose_no_more(said.heard.id)
                may_change = is_newest and self._asks.writer is not None
                chosen = as_heard(heard_in(language, said.hearings), language=language, may_change=may_change)
                self._phrases[said.heard.id] = replace(said, chosen=chosen)
        self._look_again(turn)
        if was is not None and was.turn != turn:
            self._look_again(was.turn)
        earlier = {said.heard.id: said.chosen.words for said in self._settled_in(turn) if said.heard.id < what.id}
        self._ask_what_was_said(_Choice(what, heard_in(language, hearings), earlier), turn=turn, language=language)

    def _ask_what_was_said(self, choice: _Choice, *, turn: TurnId, language: LanguageCode) -> None:
        writer = self._asks.writer
        if writer is None:
            self._place_what_follows(choice.phrase.id)
            return
        best_last = tuple(
            dict.fromkeys(" ".join([*choice.earlier.values(), each.words]) for each in reversed(choice.hearings))
        )
        for phrase in choice.earlier:
            if (choosing := self._choosing.get(phrase)) is not None and choosing.is_late:
                self._choose_no_more(phrase)
        withdraw = writer.readings(
            ToRead(language, self._voices.who_said(turn), best_last, self._before(turn)),
            partial(self._suggested, choice),
            if_late=partial(self._left_as_heard, choice),
        )
        self._choosing[choice.phrase.id] = _Choosing(choice, withdraw, is_late=False)

    def _is_late(self, choice: _Choice, *, is_late: bool) -> None:
        phrase = choice.phrase.id
        self._choosing[phrase] = replace(self._choosing[phrase], is_late=is_late)

    def _choose_no_more(self, phrase: PhraseId) -> None:
        if (choosing := self._choosing.pop(phrase, None)) is not None:
            choosing.withdraw()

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
            self._is_late(choice, is_late=True)
            self._now_chosen(choice, said, replace(said.chosen, may_change=False))

    def _still_open(self, choice: _Choice) -> Phrase | None:
        said, choosing = self._phrases.get(choice.phrase.id), self._choosing.get(choice.phrase.id)
        is_open = choosing is not None and choosing.choice is choice
        return said if is_open and isinstance(said, Phrase) else None

    def _now_chosen(self, choice: _Choice, said: Phrase, chosen: Chosen) -> None:
        self._phrases[choice.phrase.id] = replace(said, chosen=chosen)
        self._look_again(said.turn)
        self._place_what_follows(choice.phrase.id)

    def _place_what_follows(self, phrase: PhraseId) -> None:
        turn = self._phrases[phrase].turn
        for other, said in list(self._phrases.items()):
            carries_on = self._carried_on_by(said.heard)
            if said.turn != turn or carries_on is None or carries_on.after != phrase:
                continue
            now = self._turn_of(said.heard)
            if isinstance(said, _Live) and now != turn:
                self._put_live(other, replace(said, turn=now))

    def _suggested(self, choice: _Choice, readings: tuple[str, ...] | None) -> None:
        said = self._still_open(choice)
        if said is None:
            return
        among = [*choice.earlier.values(), choice.hearings[0].words]
        shared = [words for reading in readings or () if (words := shared_out(reading, among)) is not None]
        newest = [*dict.fromkeys(words[-1] for words in shared if words[-1])]
        self._is_late(choice, is_late=False)
        if newest:
            then = partial(self._decided, choice, shared)
            self._asks.judged(choice.phrase.heard, newest, language=said.chosen.language, then=then)
        elif readings == ():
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
        chosen = Chosen(
            said.chosen.language,
            said.chosen.words if is_read_later else best.words,
            or_perhaps(best, fittest_first([*(read or ()), *hearings])),
            sure=is_sure(best),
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
            if (
                not isinstance(said, Phrase)
                or said.turn != self._phrases[choice.phrase.id].turn
                or letters(words) != letters(said.chosen.words)
            ):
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


def _worth_as_read(reading: HeardAs) -> float:
    return reading.fit + _A_READING_GAINS_PER_LETTER * len(letters(reading.words))
