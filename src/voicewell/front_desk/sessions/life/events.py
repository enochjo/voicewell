from dataclasses import dataclass
from datetime import datetime, timedelta

from voicewell.front_desk.credits import SessionCost
from voicewell.shared.desk_link import HaikuUse


@dataclass(frozen=True)
class RentAsked:
    pass


@dataclass(frozen=True)
class Rented:
    cost: SessionCost


@dataclass(frozen=True)
class RentFailed:
    pass


@dataclass(frozen=True)
class RentRefused:
    why: str


@dataclass(frozen=True)
class NeverBegun:
    why: str


@dataclass(frozen=True)
class CodeFetched:
    pass


@dataclass(frozen=True)
class GpuComesUp:
    pass


@dataclass(frozen=True)
class GpuRuns:
    pass


@dataclass(frozen=True)
class GpuNotListed:
    up_since: datetime


@dataclass(frozen=True)
class LogRead:
    log: str


@dataclass(frozen=True)
class GpuEnded:
    pass


@dataclass(frozen=True)
class CalledIn:
    haiku: HaikuUse


@dataclass(frozen=True)
class SaidItEnded:
    haiku: HaikuUse
    ago: timedelta


@dataclass(frozen=True)
class Reached:
    pass


@dataclass(frozen=True)
class EndedByHand:
    pass


@dataclass(frozen=True)
class Charged:
    minutes_left: int


@dataclass(frozen=True)
class TimePassed:
    up_since: datetime


type GpuHappened = (
    RentAsked
    | Rented
    | RentFailed
    | RentRefused
    | CodeFetched
    | GpuComesUp
    | GpuRuns
    | GpuNotListed
    | LogRead
    | GpuEnded
)
type Happened = GpuHappened | NeverBegun | CalledIn | SaidItEnded | Reached | EndedByHand | Charged | TimePassed
