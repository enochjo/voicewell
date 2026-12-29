from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property

from voicewell.session.spoken_words import letters
from voicewell.session.writer import Said
from voicewell.shared.languages import Language

_IN_DOUBT_PER_LETTER = -1.0


@dataclass(frozen=True)
class Sentence:
    language: Language
    said: Said
    or_perhaps: tuple[str, ...]
    before: tuple[Said, ...]
    fit: float
    start: datetime
    end: datetime
    fits: Mapping[Language, float]

    def same_words_as(self, other: "Sentence") -> bool:
        return self.language == other.language and self.letters == other.letters

    def is_in_doubt(self) -> bool:
        return self.fit < _IN_DOUBT_PER_LETTER * len(self.letters)

    @cached_property
    def letters(self) -> str:
        return letters(self.said.words)


@dataclass(frozen=True)
class StillSaid:
    words: str


@dataclass(frozen=True)
class LookedInto:
    sentence: Sentence


@dataclass(frozen=True)
class SettledForNow:
    sentence: Sentence


@dataclass(frozen=True)
class Settled:
    sentence: Sentence


type TurnNow = StillSaid | LookedInto | SettledForNow | Settled


@dataclass(frozen=True)
class GoesOn:
    words: str


@dataclass(frozen=True)
class Pauses:
    sentence: Sentence


@dataclass(frozen=True)
class GoesAway:
    pass


@dataclass(frozen=True)
class ReadLate:
    about: Sentence


@dataclass(frozen=True)
class ReadAsNothing:
    about: Sentence


@dataclass(frozen=True)
class ReadAs:
    about: Sentence
    sentence: Sentence


@dataclass(frozen=True)
class ReadFailed:
    about: Sentence


type _Heard = GoesOn | Pauses | GoesAway
type TurnHappening = _Heard | ReadLate | ReadFailed | ReadAsNothing | ReadAs


def after(turn: TurnNow | None, happened: TurnHappening) -> TurnNow | None:
    then: TurnNow | None
    match turn:
        case None:
            then = _before_it_pauses(None, happened)
        case StillSaid():
            then = _before_it_pauses(turn, happened)
        case LookedInto():
            then = _after_looked_into(turn, happened)
        case SettledForNow():
            then = _until_it_is_read(turn, happened)
        case Settled():
            then = _after_settled(turn, happened)
    return then


def _as_heard(happened: _Heard) -> StillSaid | LookedInto | None:
    match happened:
        case GoesOn(words):
            return StillSaid(words)
        case Pauses(sentence):
            return LookedInto(sentence)
        case GoesAway():
            return None


def _before_it_pauses[Said: StillSaid | None](
    turn: Said, happened: TurnHappening
) -> StillSaid | LookedInto | Said | None:
    match happened:
        case GoesOn() | Pauses() | GoesAway():
            return _as_heard(happened)
        case ReadLate() | ReadFailed() | ReadAsNothing() | ReadAs():
            return turn


def _after_looked_into(
    turn: LookedInto, happened: TurnHappening
) -> StillSaid | LookedInto | SettledForNow | Settled | None:
    match happened:
        case ReadLate(about) if about is turn.sentence:
            return SettledForNow(turn.sentence)
        case GoesOn() | Pauses() | GoesAway() | ReadLate() | ReadFailed() | ReadAsNothing() | ReadAs():
            return _until_it_is_read(turn, happened)


def _until_it_is_read[Unread: LookedInto | SettledForNow](
    turn: Unread, happened: TurnHappening
) -> StillSaid | LookedInto | Unread | Settled | None:
    match happened:
        case GoesOn() | Pauses() | GoesAway():
            return _as_heard(happened)
        case ReadFailed(about) if about is turn.sentence:
            return Settled(turn.sentence)
        case ReadAsNothing(about) if about is turn.sentence:
            return None
        case ReadAs(about, sentence) if about is turn.sentence:
            return Settled(sentence)
        case ReadLate() | ReadFailed() | ReadAsNothing() | ReadAs():
            return turn


def _after_settled(turn: Settled, happened: TurnHappening) -> StillSaid | LookedInto | Settled | None:
    match happened:
        case GoesOn() | Pauses() | GoesAway():
            return _as_heard(happened)
        case ReadLate() | ReadFailed() | ReadAsNothing() | ReadAs():
            return turn


def sentence_of(turn: TurnNow | None) -> Sentence | None:
    match turn:
        case None | StillSaid():
            return None
        case LookedInto(sentence) | SettledForNow(sentence) | Settled(sentence):
            return sentence


def words_of(turn: TurnNow) -> str:
    match turn:
        case StillSaid(words):
            return words
        case LookedInto(sentence) | SettledForNow(sentence) | Settled(sentence):
            return sentence.said.words


def is_in_doubt(turn: TurnNow) -> bool:
    match turn:
        case StillSaid() | LookedInto():
            return False
        case SettledForNow(sentence) | Settled(sentence):
            return sentence.is_in_doubt()


def may_still_change(turn: TurnNow | None) -> bool:
    match turn:
        case StillSaid() | LookedInto():
            return True
        case None | SettledForNow() | Settled():
            return False
