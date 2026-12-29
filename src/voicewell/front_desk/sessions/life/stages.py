from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from voicewell.front_desk.credits import SessionCost


@dataclass(frozen=True)
class ToRent:
    pass


@dataclass(frozen=True)
class Renting:
    pass


@dataclass(frozen=True)
class Booting:
    cost: SessionCost
    seen_at: datetime
    not_listed_since: datetime | None = None


@dataclass(frozen=True)
class Loading:
    cost: SessionCost
    seen_at: datetime
    not_listed_since: datetime | None = None


@dataclass(frozen=True)
class NearlyReady:
    cost: SessionCost
    seen_at: datetime
    not_listed_since: datetime | None = None


@dataclass(frozen=True)
class Live:
    cost: SessionCost
    seen_at: datetime
    not_listed_since: datetime | None = None
    credits_low: bool = False


@dataclass(frozen=True)
class AskedToEnd:
    cost: SessionCost
    seen_at: datetime
    asked_at: datetime


@dataclass(frozen=True)
class ToldToEnd:
    cost: SessionCost
    asked_at: datetime
    told_at: datetime


@dataclass(frozen=True)
class Over:
    ended_at: datetime
    why: str | None
    cost: SessionCost | None
    gpu_until: datetime


@dataclass(frozen=True)
class Gone:
    ended_at: datetime
    why: str | None
    cost: SessionCost | None
    gpu_until: datetime


type Stage = ToRent | Renting | Booting | Loading | NearlyReady | Live | AskedToEnd | ToldToEnd | Over | Gone


@dataclass(frozen=True)
class SettingUp:
    cost: SessionCost
    seen_at: datetime
    not_listed_since: datetime | None = None
    got_to: Literal["rented", "running", "calling_in"] = "rented"


@dataclass(frozen=True)
class Leaving:
    cost: SessionCost
    seen_at: datetime
    asked_at: datetime
    told_at: datetime | None = None
