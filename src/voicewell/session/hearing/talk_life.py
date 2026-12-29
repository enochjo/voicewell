from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Talk:
    speaker: int
    first: int
    last: int


@dataclass(frozen=True)
class Talks:
    talk: Talk


@dataclass(frozen=True)
class MayCarryOn:
    talk: Talk


type TalkNow = Talks | MayCarryOn


@dataclass(frozen=True)
class IsHeard:
    speaker: int
    at: int


@dataclass(frozen=True)
class FallsSilent:
    pass


@dataclass(frozen=True)
class SilentTooLong:
    pass


type TalkHappening = IsHeard | FallsSilent | SilentTooLong


def after(now: TalkNow | None, happened: TalkHappening) -> TalkNow | None:
    then: TalkNow | None
    match now:
        case None:
            then = _after_nothing(happened)
        case Talks():
            then = _after_talks(now, happened)
        case MayCarryOn():
            then = _after_may_carry_on(now, happened)
    return then


def _after_nothing(happened: TalkHappening) -> Talks | None:
    match happened:
        case IsHeard(speaker, at):
            return Talks(Talk(speaker, first=at, last=at + 1))
        case FallsSilent() | SilentTooLong():
            return None


def _after_talks(now: Talks, happened: TalkHappening) -> Talks | MayCarryOn:
    match happened:
        case IsHeard(at=at):
            return Talks(replace(now.talk, last=at + 1))
        case FallsSilent():
            return MayCarryOn(now.talk)
        case SilentTooLong():
            return now


def _after_may_carry_on(now: MayCarryOn, happened: TalkHappening) -> Talks | MayCarryOn | None:
    match happened:
        case IsHeard(at=at):
            return Talks(replace(now.talk, last=at + 1))
        case FallsSilent():
            return now
        case SilentTooLong():
            return None


def is_open(now: TalkNow | None) -> bool:
    match now:
        case Talks():
            return True
        case None | MayCarryOn():
            return False


def talk_in(now: TalkNow | None) -> Talk | None:
    match now:
        case None:
            return None
        case Talks(talk) | MayCarryOn(talk):
            return talk
