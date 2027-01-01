from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace

import numpy as np

from voicewell.session.hearing import CarriesOn, LivePhrase, PhraseGone, SettledPhrase
from voicewell.session.ids import PhraseId, TurnId
from voicewell.session.phrases import Chosen, Phrase, as_heard, fittest_first, heard_in
from voicewell.session.spoken_language import are_in_other_languages, likeliest_language, misfits_of, together
from voicewell.session.turn_ends import End, end_of
from voicewell.session.voices import Voices
from voicewell.shared.languages import SpokenLanguage
from voicewell.shared.voiceprints import direction

__all__ = ["PhrasesInTurns"]


@dataclass(frozen=True)
class _Live:
    turn: TurnId
    heard: LivePhrase


class PhrasesInTurns:
    def __init__(self, voices: Voices) -> None:
        self._voices = voices
        self._phrases: dict[PhraseId, _Live | Phrase] = {}
        self._gone: dict[PhraseId, CarriesOn | None] = {}
        self._begun: dict[tuple[PhraseId, str], TurnId] = {}
        self._ended_within: dict[TurnId, Phrase] = {}
        self._changed = set[TurnId]()
        self._unheard = set[TurnId]()

    def __contains__(self, phrase: PhraseId) -> bool:
        return phrase in self._phrases

    def settled(self, phrase: PhraseId) -> Phrase | None:
        said = self._phrases.get(phrase)
        return said if isinstance(said, Phrase) else None

    def settled_in(self, turn: TurnId) -> Sequence[Phrase]:
        return sorted((said for said in self._settled() if said.turn == turn), key=lambda said: said.heard.id)

    def _settled(self) -> Sequence[Phrase]:
        everywhere = (*self._phrases.values(), *self._ended_within.values())
        return [said for said in everywhere if isinstance(said, Phrase)]

    def live_in(self, turn: TurnId) -> Sequence[LivePhrase]:
        return [said.heard for said in self._phrases.values() if isinstance(said, _Live) and said.turn == turn]

    def goes(self, gone: PhraseGone) -> AbstractSet[TurnId]:
        self._gone[gone.id] = gone.carried_on
        if (was := self._phrases.pop(gone.id, None)) is not None:
            self._changed.add(was.turn)
            self._unheard.add(was.turn)
        return self._what_changed()

    def is_said(self, what: LivePhrase) -> AbstractSet[TurnId]:
        self._gone.pop(what.id, None)
        self._put(what.id, _Live(self._turn_for(what), what))
        return self._what_changed()

    def settles(self, what: SettledPhrase, *, may_change: bool) -> AbstractSet[TurnId]:
        self._gone.pop(what.id, None)
        hearings = fittest_first(what.heard.hearings)
        misfits, turn = misfits_of(hearings), self._turn_for(what)
        so_far = self.settled_in(turn)
        if so_far and are_in_other_languages(misfits, together([said.misfits for said in so_far])):
            turn = self._begun_by(what.id, after="")
        language = hearings[0].language
        chosen = as_heard(heard_in(language, hearings), language=language, may_change=may_change)
        self._put(what.id, Phrase(turn, what, hearings, misfits, chosen))
        self._puts_in_one_language(turn, newest=what.id)
        self._place_what_follows(what.id)
        return self._what_changed()

    def is_decided(self, phrase: PhraseId, chosen: Chosen, *, earlier: Mapping[PhraseId, str]) -> AbstractSet[TurnId]:
        decided = self._phrase(phrase)
        for other, words in earlier.items():
            said = self.settled(other)
            if said is not None and said.turn == decided.turn:
                self._put(other, replace(said, chosen=said.chosen.written_as(words, read_with=phrase)))
        self._put(phrase, replace(decided, chosen=chosen))
        self._place_what_follows(phrase)
        return self._what_changed()

    def _puts_in_one_language(self, turn: TurnId, *, newest: PhraseId) -> None:
        in_turn = self.settled_in(turn)
        language = self._likeliest_language(turn, in_turn)
        for said in in_turn:
            if said.chosen.language != language:
                may_change = said.heard.id == newest and said.chosen.may_change
                chosen = as_heard(heard_in(language, said.hearings), language=language, may_change=may_change)
                self._put(said.heard.id, replace(said, chosen=chosen))

    def _likeliest_language(self, turn: TurnId, in_turn: Sequence[Phrase]) -> SpokenLanguage:
        self._hear_who_says()
        voice = self._voices.who_said(turn)
        elsewhere = [said for said in self._settled() if said.turn != turn]
        habits = [said.misfits for said in elsewhere if self._voices.who_said(said.turn) == voice]
        return likeliest_language(together([said.misfits for said in in_turn]), habits=together(habits))

    def _hear_who_says(self) -> None:
        unheard, self._unheard = self._unheard, set()
        for turn in sorted(unheard):
            if settled := [said.heard for said in self.settled_in(turn)]:
                seconds = np.array([phrase.seconds_alone for phrase in settled])
                sound = direction(seconds @ np.array([phrase.heard.voiceprint for phrase in settled]))
                self._voices.heard(turn, tuple(sound.tolist()), float(seconds.sum()), settled=True)
            elif live := self.live_in(turn):
                self._voices.heard(turn, live[-1].heard.voiceprint, live[-1].seconds_alone, settled=False)
            else:
                self._voices.gone(turn)

    def _phrase(self, phrase: PhraseId) -> Phrase:
        said = self.settled(phrase)
        assert said is not None, "only words that have settled are chosen"
        return said

    def _put(self, phrase: PhraseId, said: _Live | Phrase) -> None:
        was = self._phrases.get(phrase)
        left = set[TurnId]() if was is None or was.turn == said.turn else {was.turn}
        self._changed |= {said.turn, *left}
        self._unheard |= left
        sounds_new = was is None or was.turn != said.turn or was.heard != said.heard
        if sounds_new and (isinstance(said, Phrase) or not self.settled_in(said.turn)):
            self._unheard.add(said.turn)
        self._phrases[phrase] = said

    def _what_changed(self) -> AbstractSet[TurnId]:
        self._hear_who_says()
        changed, self._changed = self._changed, set()
        return changed

    def _place_what_follows(self, phrase: PhraseId) -> None:
        for other, said in list(self._phrases.items()):
            carries_on = self._carried_on_by(said.heard)
            if carries_on is None or carries_on.after != phrase:
                continue
            turn = self._turn_for(said.heard)
            if isinstance(said, _Live) and turn != said.turn:
                self._put(other, replace(said, turn=turn))
                self._place_what_follows(other)

    def _turn_for(self, what: LivePhrase | SettledPhrase) -> TurnId:
        carries_on = self._carried_on_by(what)
        last = None if carries_on is None else self._phrases.get(carries_on.after)
        if carries_on is None or last is None:
            already = self._phrases.get(what.id)
            return self._begun_by(what.id, after="") if already is None else already.turn
        if isinstance(last, _Live) or last.chosen.may_change:
            return last.turn
        already = self._phrases.get(what.id)
        end = end_of(
            [said for said in self.settled_in(last.turn) if said.heard.id <= last.heard.id],
            pause=carries_on.pause,
            is_answered=last.turn != max(said.turn for said in self._phrases.values()),
            goes_on=already is not None and already.turn == last.turn,
        )
        return last.turn if end is None else self._ends(last.turn, end, then=what.id)

    def _carried_on_by(self, what: LivePhrase | SettledPhrase) -> CarriesOn | None:
        carries_on = what.carries_on
        while carries_on is not None and carries_on.after in self._gone:
            carries_on = self._gone[carries_on.after]
        return carries_on

    def _begun_by(self, phrase: PhraseId, *, after: str) -> TurnId:
        return self._begun.setdefault((phrase, after), TurnId(len(self._begun) + 1))

    def _ends(self, turn: TurnId, end: End, *, then: PhraseId) -> TurnId:
        parted = self._phrase(end.phrase)
        moved = [phrase for phrase, said in self._phrases.items() if said.turn == turn and phrase > end.phrase]
        if end.words == parted.chosen.words:
            goes_on_in = self._begun_by(min([then, *moved]), after="")
        else:
            goes_on_in = self._begun_by(end.phrase, after=end.words)
            self._ended_within[turn], rest = parted.parted_after(end.words, goes_on_in=goes_on_in)
            self._put(end.phrase, rest)
        for phrase in moved:
            self._put(phrase, replace(self._phrases[phrase], turn=goes_on_in))
        return goes_on_in
