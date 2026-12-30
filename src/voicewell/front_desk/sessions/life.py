import math
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Literal

from voicewell.front_desk.credits import SessionCost
from voicewell.gpus import LEFT_OUT_FOR, GpuState, RentedGpu
from voicewell.shared.desk_link import Orders, SessionNow
from voicewell.shared.speech_models import SpeechModels

_USUAL_START_LIMIT_MINUTES = 10
_DOWNLOADS_GB_A_MINUTE = 3
_LOOKED_AT_EVERY = timedelta(minutes=1)
STAYS_AFTER_FAILING = _LOOKED_AT_EVERY * 1.5
_ADDRESS_TRIED_EVERY = timedelta(seconds=2)
_HEARS_WITHIN = timedelta(minutes=1)
_LEAVES_WITHIN = timedelta(seconds=30)
_LOW_AT_MINUTES_LEFT = 5

DID_NOT_START = "The session couldn't start. Please try again."
_CREDITS_RAN_OUT = "Your Credits ran out before the session was ready."


@dataclass(frozen=True)
class Renting:
    pass


@dataclass(frozen=True)
class SettingUp:
    cost: SessionCost
    seen_at: datetime
    not_listed_since: datetime | None = None
    got_to: Literal["rented", "running", "calling_in"] = "rented"


@dataclass(frozen=True)
class Live:
    cost: SessionCost
    seen_at: datetime
    not_listed_since: datetime | None = None
    credits_low: bool = False


@dataclass(frozen=True)
class Leaving:
    cost: SessionCost
    seen_at: datetime
    asked_at: datetime
    told_at: datetime | None = None


@dataclass(frozen=True)
class Over:
    ended_at: datetime
    why: str | None
    cost: SessionCost | None
    gpu_until: datetime


@dataclass(frozen=True)
class Gone(Over):
    pass


type Stage = Renting | SettingUp | Live | Leaving | Over | Gone


@dataclass(frozen=True)
class GpuListed:
    state: GpuState

    def changes(self, stage: Stage, now: datetime) -> Stage:
        match stage:
            case SettingUp(got_to="rented") if self.state is GpuState.RUNNING:
                return replace(stage, seen_at=now, not_listed_since=None, got_to="running")
            case SettingUp() | Live():
                return replace(stage, seen_at=now, not_listed_since=None)
            case Renting() | Leaving() | Over():
                return stage


@dataclass(frozen=True)
class Rented:
    gpu: RentedGpu

    def changes(self, stage: Stage, now: datetime) -> Stage:
        if not isinstance(stage, Renting):
            return stage
        cost = SessionCost(self.gpu.card, self.gpu.dollars_per_hour, self.gpu.rented_at, ready_at=None, haiku=None)
        return GpuListed(self.gpu.state).changes(SettingUp(cost, now), now)


@dataclass(frozen=True)
class NotRented:
    why: str | None

    def changes(self, stage: Stage, now: datetime) -> Stage:
        return _start_over(now, self.why or DID_NOT_START) if isinstance(stage, Renting) else stage


@dataclass(frozen=True)
class NeverBegun:
    why: str

    def changes(self, _stage: Stage, now: datetime) -> Stage:
        return Gone(now, self.why, cost=None, gpu_until=now)


@dataclass(frozen=True)
class CodeFetched:
    def changes(self, stage: Stage, now: datetime) -> Stage:
        return GpuListed(GpuState.RUNNING).changes(stage, now)


@dataclass(frozen=True)
class GpuNotListed:
    up_since: datetime

    def changes(self, stage: Stage, now: datetime) -> Stage:
        if not isinstance(stage, SettingUp | Live):
            return stage
        if stage.not_listed_since is None or stage.not_listed_since < self.up_since:
            return replace(stage, not_listed_since=now)
        if now < stage.not_listed_since + LEFT_OUT_FOR:
            return stage
        why = DID_NOT_START if isinstance(stage, SettingUp) else None
        return Over(stage.seen_at, why, stage.cost, gpu_until=now)


@dataclass(frozen=True)
class CalledIn:
    said: SessionNow

    def changes(self, stage: Stage, now: datetime) -> Stage:
        if self.said.ended_ago is not None:
            return _reported_its_end(stage, now, ended_at=now - self.said.ended_ago, said=self.said)
        match stage:
            case SettingUp():
                return replace(stage, seen_at=now, not_listed_since=None, got_to="calling_in")
            case Live():
                return replace(
                    stage, cost=replace(stage.cost, haiku=self.said.haiku), seen_at=now, not_listed_since=None
                )
            case Leaving():
                return replace(stage, cost=replace(stage.cost, haiku=self.said.haiku), told_at=stage.told_at or now)
            case Renting() | Over():
                return stage


@dataclass(frozen=True)
class Reached:
    def changes(self, stage: Stage, now: datetime) -> Stage:
        return Live(replace(stage.cost, ready_at=now), now) if isinstance(stage, SettingUp) else stage


@dataclass(frozen=True)
class EndedByHand:
    def changes(self, stage: Stage, now: datetime) -> Stage:
        match stage:
            case Renting():
                return _start_over(now, None)
            case SettingUp():
                return _set_up_no_more(stage, now, ended_at=now, why=None)
            case Live():
                return Leaving(stage.cost, stage.seen_at, asked_at=now)
            case Leaving() | Over():
                return stage


@dataclass(frozen=True)
class TimePassed:
    up_since: datetime
    speech_models: SpeechModels

    def changes(self, stage: Stage, now: datetime) -> Stage:
        limit_minutes = start_limit_minutes(self.speech_models)
        limit = timedelta(minutes=limit_minutes)
        match stage:
            case SettingUp() if now >= max(stage.cost.rented_at + limit, self.up_since + _HEARS_WITHIN):
                why = f"The session wasn't ready within {limit_minutes} minutes. Please try again."
                return _set_up_no_more(stage, now, ended_at=stage.cost.rented_at + limit, why=why)
            case Leaving() if now >= _leaves_by(stage, self.up_since):
                ran_until = (
                    _ran_until(stage.seen_at, ended_at=stage.asked_at) if stage.told_at is None else stage.asked_at
                )
                return Over(ran_until, None, stage.cost, gpu_until=now)
            case Renting() | SettingUp() | Live() | Leaving() | Over():
                return stage


@dataclass(frozen=True)
class GpuEnded:
    def changes(self, stage: Stage, _now: datetime) -> Stage:
        assert isinstance(stage, Over), "only a session that is over loses its GPU"
        return Gone(stage.ended_at, stage.why, stage.cost, stage.gpu_until)


type Happened = (
    Rented
    | NotRented
    | NeverBegun
    | CodeFetched
    | GpuListed
    | GpuNotListed
    | CalledIn
    | Reached
    | EndedByHand
    | TimePassed
    | GpuEnded
)


def start_limit_minutes(speech_models: SpeechModels) -> int:
    more_gb = max(0, speech_models.download_gb - SpeechModels().download_gb)
    return _USUAL_START_LIMIT_MINUTES + math.ceil(more_gb / _DOWNLOADS_GB_A_MINUTE)


def begun() -> Stage:
    return Renting()


def charged(stage: SettingUp | Live, now: datetime, *, minutes_left: int) -> Stage:
    match stage:
        case SettingUp():
            return stage if minutes_left > 0 else _set_up_no_more(stage, now, ended_at=now, why=_CREDITS_RAN_OUT)
        case Live():
            low = minutes_left <= _LOW_AT_MINUTES_LEFT
            return replace(stage, credits_low=low) if minutes_left > 0 else EndedByHand().changes(stage, now)


def _reported_its_end(stage: Stage, now: datetime, *, ended_at: datetime, said: SessionNow) -> Stage:
    match stage:
        case SettingUp():
            return Over(ended_at, DID_NOT_START, stage.cost, now + _LEAVES_WITHIN)
        case Live():
            return Over(ended_at, None, replace(stage.cost, haiku=said.haiku), now + _LEAVES_WITHIN)
        case Leaving():
            cost = replace(stage.cost, haiku=said.haiku)
            return Over(min(ended_at, stage.asked_at), None, cost, (stage.told_at or now) + _LEAVES_WITHIN)
        case Renting() | Over():
            return stage


def next_look(stage: Stage, now: datetime, *, up_since: datetime) -> datetime:
    match stage:
        case Renting():
            return now
        case SettingUp(got_to="calling_in") if not unseen(stage, now):
            return now + _ADDRESS_TRIED_EVERY
        case SettingUp() | Live():
            return now + _LOOKED_AT_EVERY if unseen(stage, now) else stage.seen_at + _LOOKED_AT_EVERY
        case Leaving():
            return _leaves_by(stage, up_since)
        case Over():
            return stage.gpu_until


def unseen(stage: SettingUp | Live, now: datetime) -> bool:
    return now >= stage.seen_at + _LOOKED_AT_EVERY


def orders(stage: Stage, said: SessionNow) -> Orders | None:
    if isinstance(stage, Renting) and said.ended_ago is not None:
        return None
    return Orders(credits_low=isinstance(stage, Live) and stage.credits_low, end=isinstance(stage, Leaving | Over))


def _start_over(now: datetime, why: str | None) -> Over:
    return Over(now, why, cost=None, gpu_until=now)


def _set_up_no_more(stage: SettingUp, now: datetime, *, ended_at: datetime, why: str | None) -> Over:
    return Over(_ran_until(stage.seen_at, ended_at=ended_at), why, stage.cost, gpu_until=now)


def _ran_until(seen_at: datetime, *, ended_at: datetime) -> datetime:
    return ended_at if ended_at < seen_at + _LOOKED_AT_EVERY else seen_at


def _leaves_by(stage: Leaving, up_since: datetime) -> datetime:
    if stage.told_at is None:
        return max(stage.asked_at, up_since) + _HEARS_WITHIN
    return max(stage.told_at, up_since) + _LEAVES_WITHIN
