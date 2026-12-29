from dataclasses import dataclass

from voicewell.session.hearing.recording import Speech, TurnKey


@dataclass(frozen=True)
class Counted:
    said: Speech


@dataclass(frozen=True)
class GaveWay:
    said: Speech
    to: frozenset[TurnKey]


type EndedSpeech = Counted | GaveWay


@dataclass(frozen=True)
class Counts:
    said: Speech


@dataclass(frozen=True)
class GivesWay:
    said: Speech
    to: frozenset[TurnKey]


@dataclass(frozen=True)
class WasHeardElsewhere:
    said: Speech


@dataclass(frozen=True)
class AnotherCounts:
    turn: TurnKey


@dataclass(frozen=True)
class EveryoneIsPast:
    since: float


type EndedHappening = Counts | GivesWay | WasHeardElsewhere | AnotherCounts | EveryoneIsPast


def after(ended: EndedSpeech | None, happened: EndedHappening) -> EndedSpeech | None:
    then: EndedSpeech | None
    match ended:
        case None:
            then = _after_nothing(happened)
        case Counted():
            then = _after_counted(ended, happened)
        case GaveWay():
            then = _after_gave_way(ended, happened)
    return then


def _after_nothing(happened: EndedHappening) -> Counted | GaveWay | None:
    match happened:
        case Counts(said):
            return Counted(said)
        case GivesWay(said, to):
            return GaveWay(said, to)
        case WasHeardElsewhere() | AnotherCounts() | EveryoneIsPast():
            return None


def _after_counted(ended: Counted, happened: EndedHappening) -> Counted | None:
    match happened:
        case Counts(said) | GivesWay(said) | WasHeardElsewhere(said):
            return Counted(said)
        case EveryoneIsPast(since) if ended.said.to < since:
            return None
        case AnotherCounts() | EveryoneIsPast():
            return ended


def _after_gave_way(ended: GaveWay, happened: EndedHappening) -> Counted | GaveWay | None:
    match happened:
        case Counts(said):
            return Counted(said)
        case GivesWay(said, to):
            return GaveWay(said, to)
        case WasHeardElsewhere():
            return None
        case AnotherCounts(turn) if turn in ended.to:
            return None
        case AnotherCounts() | EveryoneIsPast():
            return ended


def is_counted(ended: EndedSpeech | None) -> bool:
    match ended:
        case Counted():
            return True
        case None | GaveWay():
            return False


def counted_in(ended: EndedSpeech) -> Speech | None:
    match ended:
        case Counted(said):
            return said
        case GaveWay():
            return None


def waits_for_none_of(ended: EndedSpeech, still_open: frozenset[TurnKey]) -> Speech | None:
    match ended:
        case Counted():
            return None
        case GaveWay(said, to):
            return said if still_open.isdisjoint(to) else None
