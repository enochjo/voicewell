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
    IsAnswered,
    IsSaid,
    JudgingOf,
    Leaves,
    Moment,
    Names,
    ReadingOf,
    Settles,
    TimePasses,
    phrases_in,
    read_as,
)

__all__ = ["GIVEN_UP_ON_AFTER_SECONDS", "Phrase", "Sentences", "Turn"]

GIVEN_UP_ON_AFTER_SECONDS = 8.0
_A_LONG_TURN_SECONDS = 8.0


@dataclass(frozen=True)
class Phrase:
    turn: TurnId
    words: str
    is_live: bool
    may_change: bool
    is_long: bool
    is_read: bool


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


class Sentences:
    def __init__(self) -> None:
        self.now: dict[TurnId, Turn] = {}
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
        return {turn for turn, now in self.now.items() if now.may_change}

    def settled_as(self, words: str) -> TurnId | None:
        return next((turn for turn, now in self.now.items() if now.stands == words), None)

    def are_looked_into(self, asked: Asked) -> None:
        question = asked.question
        assert isinstance(question, ReadingOf | JudgingOf), "only a Phrase is looked into"
        said = self.phrases[question.phrase]
        if isinstance(question, ReadingOf):
            settled = self.now[said.turn].settled
            so_far = " ".join(words for phrase, words in settled.items() if phrase <= question.phrase)
            assert question.words == so_far, f"{question} is asked, where {so_far} was said"
        else:
            read = phrases_in(self._read[question.phrase])[question.phrase]
            assert question.words == read, f"{question} is asked, where {read} was read"
        self._looked_into.append(asked)

    def follow(self, moment: Moment) -> AbstractSet[TurnId]:
        match moment.event:
            case IsSaid(phrase) | Settles(phrase) as event:
                return self._becomes(phrase, self._as_said(event))
            case Goes(phrase):
                return self._becomes(phrase, None)
            case IsAnswered() if moment.answered in self._looked_into:
                return self._is_found(moment.event)
            case TimePasses():
                return self._left_as_heard(moment.asked)
            case (
                IsAnswered() | CreditsAre() | FrontDeskEndsIt() | Arrives() | Leaves() | Chooses() | Names() | EndsIt()
            ):
                return set()

    def _as_said(self, event: IsSaid | Settles) -> Phrase:
        self._carries_on[event.phrase] = event.carries_on
        turn = self._turn_of(event.phrase)
        is_live = isinstance(event, IsSaid)
        is_long = isinstance(event, Settles) and event.seconds >= _A_LONG_TURN_SECONDS
        return Phrase(turn, event.words, is_live=is_live, may_change=True, is_long=is_long, is_read=False)

    def _turn_of(self, phrase: PhraseId) -> TurnId:
        before = self._carries_on[phrase]
        while before is not None and before not in self.phrases:
            before = self._carries_on[before]
        if before is None:
            return self.phrases[phrase].turn if phrase in self.phrases else self._begun_by(phrase)
        last = self.phrases[before]
        return self._begun_by(phrase) if self._ended_a_turn(last) else last.turn

    def _begun_by(self, phrase: PhraseId) -> TurnId:
        return self._begun.setdefault(phrase, TurnId(len(self._begun) + 1))

    def _ended_a_turn(self, last: Phrase) -> bool:
        if last.is_live or last.may_change:
            return False
        is_long = any(each.is_long for each in self.phrases.values() if each.turn == last.turn and not each.is_live)
        return is_long and (not last.is_read or last.words.endswith("."))

    def _left_as_heard(self, asked: Sequence[Asked]) -> AbstractSet[TurnId]:
        late = [each for each in self._looked_into if each in asked and each.seconds >= GIVEN_UP_ON_AFTER_SECONDS]
        phrases = [each.question.phrase for each in late if isinstance(each.question, ReadingOf)]
        left = [phrase for phrase in phrases if self.phrases[phrase].may_change]
        return {turn for phrase in left for turn in self._stays(phrase, self.phrases[phrase].words)}

    def _is_found(self, answer: IsAnswered) -> AbstractSet[TurnId]:
        question, how = answer.question, answer.how
        assert isinstance(question, ReadingOf | JudgingOf), "only a Phrase is looked into"
        if how in {"confirms the words", "finds other words"}:
            self._read[question.phrase] = read_as(question.words, how)
            return set()
        if how == "finds no words":
            return self._becomes(question.phrase, None)
        self._looked_into = [asked for asked in self._looked_into if _phrase_of(asked) != question.phrase]
        if how == "fails":
            return self._stays(question.phrase, self.phrases[question.phrase].words)
        for phrase, words in phrases_in(self._read[question.phrase]).items():
            said = self.phrases.get(phrase)
            is_beside = said is not None and said.turn == self.phrases[question.phrase].turn
            if said is not None and is_beside and _letters(said.words) == _letters(words):
                self.phrases[phrase] = replace(said, words=words, is_read=True)
        self.phrases[question.phrase] = replace(self.phrases[question.phrase], is_read=True)
        return self._stays(question.phrase, question.words)

    def _stays(self, phrase: PhraseId, words: str) -> AbstractSet[TurnId]:
        self.phrases[phrase] = replace(self.phrases[phrase], words=words, may_change=False)
        turn = self.phrases[phrase].turn
        for other, said in sorted(self.phrases.items()):
            if other > phrase and said.turn == turn:
                self.phrases[other] = replace(said, turn=self._turn_of(other))
        return self._look_again() | {turn}

    def _becomes(self, phrase: PhraseId, now: Phrase | None) -> AbstractSet[TurnId]:
        was = self.phrases.pop(phrase, None)
        if now is not None:
            self.phrases[phrase] = now
        self._looked_into = [asked for asked in self._looked_into if _phrase_of(asked) != phrase]
        return self._look_again() | {each.turn for each in (was, now) if each is not None}

    def _look_again(self) -> AbstractSet[TurnId]:
        before, turns = self.now, dict[TurnId, list[PhraseId]]()
        for phrase, said in sorted(self.phrases.items()):
            turns.setdefault(said.turn, []).append(phrase)
        self.now = {turn: self._as_one(phrases) for turn, phrases in turns.items()}
        return {turn for turn in before.keys() | self.now.keys() if before.get(turn) != self.now.get(turn)}

    def _as_one(self, phrases: Sequence[PhraseId]) -> Turn:
        said = {phrase: self.phrases[phrase] for phrase in phrases}
        return Turn(
            settled={phrase: each.words for phrase, each in said.items() if not each.is_live},
            being_said=[each.words for each in said.values() if each.is_live],
            may_change=any(each.may_change for each in said.values()),
        )

    def check_that_each_settles(self, asked: Sequence[Asked]) -> None:
        looked_into = {_phrase_of(each) for each in self._looked_into if each in asked}
        for phrase, now in self.phrases.items():
            assert now.is_live or not now.may_change or phrase in looked_into, f"Phrase {phrase} never settles"


def _letters(words: str) -> str:
    return words.lower().rstrip(".")


def _phrase_of(asked: Asked) -> PhraseId | None:
    return asked.question.phrase if isinstance(asked.question, ReadingOf | JudgingOf) else None
