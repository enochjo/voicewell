from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace

from voicewell.session.ids import PhraseId, TurnId
from voicewell.test_session.played_orders import (
    Arrives,
    Asked,
    Chooses,
    CreditsAre,
    EndsIt,
    FrontDeskEndsIt,
    Goes,
    How,
    IsAnswered,
    IsSaid,
    JudgingOf,
    Leaves,
    Moment,
    Names,
    Question,
    ReadingOf,
    Settles,
    TimePasses,
    phrases_in,
    read_as,
)

__all__ = ["GIVEN_UP_ON_AFTER_SECONDS", "Turn", "WhatWasSaid"]

GIVEN_UP_ON_AFTER_SECONDS = 8.0
_ENDS_WITH_A_SENTENCE_AFTER_SECONDS = 8.0
_ENDS_ANYWHERE_AFTER_SECONDS = 20.0


@dataclass(frozen=True)
class Phrase:
    turn: TurnId
    words: str
    is_live: bool
    may_change: bool
    seconds: float
    read_with: PhraseId | None

    def written_as(self, words: str, *, read_with: PhraseId) -> "Phrase":
        was_read_later = self.read_with is not None and self.read_with >= read_with
        if was_read_later or _letters(words) != _letters(self.words):
            return self
        return replace(self, words=words, read_with=read_with)


@dataclass(frozen=True)
class Turn:
    settled: Mapping[PhraseId, str]
    being_said: Sequence[str]
    may_change: bool

    @property
    def stands(self) -> str:
        return " ".join(self.settled.values())

    @property
    def letters(self) -> Mapping[PhraseId, str]:
        return {phrase: _letters(words) for phrase, words in self.settled.items()}

    @property
    def words(self) -> str:
        return " ".join([*self.settled.values(), *self.being_said])


class WhatWasSaid:
    def __init__(self) -> None:
        self.turns: dict[TurnId, Turn] = {}
        self.phrases: dict[PhraseId, Phrase] = {}
        self._carries_on: dict[PhraseId, PhraseId | None] = {}
        self._looked_into: list[Asked] = []
        self._read: dict[PhraseId, str] = {}
        self._begun: dict[PhraseId, TurnId] = {}

    @property
    def anything_was_said(self) -> bool:
        return bool(self._carries_on)

    def was_heard(self, phrase: PhraseId) -> bool:
        return phrase in self._carries_on

    @property
    def still_changing(self) -> AbstractSet[TurnId]:
        return {turn for turn, now in self.turns.items() if now.may_change}

    def may_be_asked(self) -> AbstractSet[Question]:
        asked = {_phrase_of(each.question) for each in self._looked_into}
        judgings = {JudgingOf(phrase, phrases_in(read)[phrase]) for phrase, read in self._read.items()}
        readings = {
            ReadingOf(phrase, self._up_to(phrase))
            for phrase, said in self.phrases.items()
            if said.may_change and not said.is_live and phrase not in asked
        }
        return readings | (judgings - {each.question for each in self._looked_into})

    def _up_to(self, phrase: PhraseId) -> str:
        settled = self.turns[self.phrases[phrase].turn].settled
        return " ".join(words for each, words in settled.items() if each <= phrase)

    def is_looked_into(self, asked: Asked) -> None:
        self._looked_into.append(asked)

    def left_waiting(self, asked: Sequence[Asked]) -> AbstractSet[PhraseId]:
        looked_into = {_phrase_of(each.question) for each in self._looked_into if each in asked}
        waiting = {phrase for phrase, said in self.phrases.items() if said.may_change and not said.is_live}
        return waiting - looked_into

    def follow(self, moment: Moment) -> AbstractSet[TurnId]:
        match moment.event:
            case IsSaid(phrase) | Settles(phrase) as event:
                return self._becomes(phrase, self._as_said(event))
            case Goes(phrase):
                return self._becomes(phrase, None)
            case IsAnswered(ReadingOf() | JudgingOf() as question, how) if moment.answered in self._looked_into:
                return self._is_found(question, how)
            case TimePasses():
                return self._left_as_heard(moment.asked)
            case (
                IsAnswered() | CreditsAre() | FrontDeskEndsIt() | Arrives() | Leaves() | Chooses() | Names() | EndsIt()
            ):
                return set()

    def _as_said(self, event: IsSaid | Settles) -> Phrase:
        self._carries_on[event.phrase] = event.carries_on
        turn = self._turn_of(event.phrase)
        is_live, seconds = (True, 0.0) if isinstance(event, IsSaid) else (False, event.seconds)
        return Phrase(turn, event.words, is_live=is_live, may_change=True, seconds=seconds, read_with=None)

    def _turn_of(self, phrase: PhraseId) -> TurnId:
        before = self._carried_on_by(phrase)
        if before is None:
            return self.phrases[phrase].turn if phrase in self.phrases else self._begun_by(phrase)
        last = self.phrases[before]
        return self._begun_by(phrase) if self._ended_a_turn(last) else last.turn

    def _carried_on_by(self, phrase: PhraseId) -> PhraseId | None:
        before = self._carries_on[phrase]
        while before is not None and before not in self.phrases:
            before = self._carries_on[before]
        return before

    def _begun_by(self, phrase: PhraseId) -> TurnId:
        return self._begun.setdefault(phrase, TurnId(len(self._begun) + 1))

    def _ended_a_turn(self, last: Phrase) -> bool:
        if last.is_live or last.may_change:
            return False
        seconds = max(each.seconds for each in self.phrases.values() if each.turn == last.turn)
        may_be_over = last.read_with is None or last.words.endswith(".")
        return seconds >= (_ENDS_WITH_A_SENTENCE_AFTER_SECONDS if may_be_over else _ENDS_ANYWHERE_AFTER_SECONDS)

    def _left_as_heard(self, asked: Sequence[Asked]) -> AbstractSet[TurnId]:
        late = [each for each in self._looked_into if each in asked and each.seconds >= GIVEN_UP_ON_AFTER_SECONDS]
        phrases = [each.question.phrase for each in late if isinstance(each.question, ReadingOf)]
        left = [phrase for phrase in phrases if self.phrases[phrase].may_change]
        return {turn for phrase in left for turn in self._stays(phrase, self.phrases[phrase].words)}

    def _is_found(self, question: ReadingOf | JudgingOf, how: How) -> AbstractSet[TurnId]:
        if how in {"confirms the words", "finds other words"}:
            self._read[question.phrase] = read_as(question.words, how)
            return set()
        if how == "finds no words":
            return self._becomes(question.phrase, None)
        read = self._read.pop(question.phrase, "")
        self._are_looked_into_no_more(question.phrase)
        if how == "fails":
            return self._stays(question.phrase, self.phrases[question.phrase].words)
        turn = self.phrases[question.phrase].turn
        for phrase, words in phrases_in(read).items():
            said = self.phrases.get(phrase)
            if said is not None and said.turn == turn:
                self.phrases[phrase] = said.written_as(words, read_with=question.phrase)
        newest = self.phrases[question.phrase]
        if _letters(newest.words) != _letters(question.words):
            self.phrases[question.phrase] = replace(newest, words=question.words, read_with=question.phrase)
        return self._stays(question.phrase, self.phrases[question.phrase].words)

    def _are_looked_into_no_more(self, phrase: PhraseId) -> None:
        self._looked_into = [asked for asked in self._looked_into if _phrase_of(asked.question) != phrase]

    def _stays(self, phrase: PhraseId, words: str) -> AbstractSet[TurnId]:
        self.phrases[phrase] = replace(self.phrases[phrase], words=words, may_change=False)
        self._place_what_follows(phrase)
        return self._look_again() | {self.phrases[phrase].turn}

    def _place_what_follows(self, phrase: PhraseId) -> None:
        turn, placed = self.phrases[phrase].turn, {phrase}
        for other, said in sorted(self.phrases.items()):
            if said.turn == turn or said.is_live:
                is_next = self._carried_on_by(other) in placed
                if is_next and (now := self._turn_of(other)) != said.turn:
                    self.phrases[other] = replace(said, turn=now)
                    placed.add(other)

    def _becomes(self, phrase: PhraseId, now: Phrase | None) -> AbstractSet[TurnId]:
        was = self.phrases.pop(phrase, None)
        if now is not None:
            self.phrases[phrase] = now
            self._place_what_follows(phrase)
        self._read.pop(phrase, None)
        self._are_looked_into_no_more(phrase)
        return self._look_again() | {each.turn for each in (was, now) if each is not None}

    def _look_again(self) -> AbstractSet[TurnId]:
        before, turns = self.turns, dict[TurnId, list[PhraseId]]()
        for phrase, said in sorted(self.phrases.items()):
            turns.setdefault(said.turn, []).append(phrase)
        self.turns = {turn: self._as_one(phrases) for turn, phrases in turns.items()}
        return {turn for turn in before.keys() | self.turns.keys() if before.get(turn) != self.turns.get(turn)}

    def _as_one(self, phrases: Sequence[PhraseId]) -> Turn:
        said = {phrase: self.phrases[phrase] for phrase in phrases}
        return Turn(
            settled={phrase: each.words for phrase, each in said.items() if not each.is_live},
            being_said=[each.words for each in said.values() if each.is_live],
            may_change=any(each.may_change for each in said.values()),
        )


def _letters(words: str) -> str:
    return words.lower().rstrip(".")


def _phrase_of(question: Question) -> PhraseId | None:
    return question.phrase if isinstance(question, ReadingOf | JudgingOf) else None
