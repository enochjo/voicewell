from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Literal

from voicewell.front_desk.credits import SessionCost
from voicewell.gpus import LEFT_OUT_FOR, GpuState, RentedGpu
from voicewell.shared.desk_link import Orders, SessionNow
from voicewell.shared.wire import read_any_version

_START_LIMIT = timedelta(minutes=10)
_LOOKED_AT_EVERY = timedelta(minutes=1)
STAYS_AFTER_FAILING = _LOOKED_AT_EVERY * 1.5
_ADDRESS_TRIED_EVERY = timedelta(seconds=2)
_HEARS_WITHIN = timedelta(minutes=1)
_LEAVES_WITHIN = timedelta(seconds=30)
_LOW_AT_MINUTES_LEFT = 5

DID_NOT_START = "The session couldn't start. Please try again."
_TOOK_TOO_LONG = f"The session wasn't ready within {_START_LIMIT // timedelta(minutes=1)} minutes. Please try again."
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
class Gone:
    ended_at: datetime
    why: str | None
    cost: SessionCost | None
    gpu_until: datetime


type Stage = Renting | SettingUp | Live | Leaving | Over | Gone


@dataclass(frozen=True)
class Rented:
    gpu: RentedGpu


@dataclass(frozen=True)
class NotRented:
    why: str | None


@dataclass(frozen=True)
class NeverBegun:
    why: str


@dataclass(frozen=True)
class GpuSeen:
    state: GpuState


@dataclass(frozen=True)
class GpuNotListed:
    up_since: datetime


@dataclass(frozen=True)
class GpuEnded:
    pass


@dataclass(frozen=True)
class CalledIn:
    said: SessionNow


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


type Happened = (
    Rented
    | NotRented
    | NeverBegun
    | GpuSeen
    | GpuNotListed
    | GpuEnded
    | CalledIn
    | Reached
    | EndedByHand
    | Charged
    | TimePassed
)


def begun() -> Renting:
    return Renting()


def stage_saved(text: str) -> Stage:
    return read_any_version(text, Stage)


def after(stage: Stage, happened: Happened, now: datetime) -> Stage:
    then: Stage
    match stage:
        case Renting():
            then = _after_renting(stage, happened, now)
        case SettingUp():
            then = _after_setting_up(stage, happened, now)
        case Live():
            then = _after_live(stage, happened, now)
        case Leaving():
            then = _after_leaving(stage, happened, now)
        case Over():
            then = _after_over(stage, happened)
        case Gone():
            then = stage
    return then


def _after_renting(stage: Renting, happened: Happened, now: datetime) -> Renting | SettingUp | Over | Gone:
    match happened:
        case Rented(gpu):
            cost = SessionCost(gpu.card, gpu.dollars_per_hour, gpu.rented_at, ready_at=None, haiku=None)
            return SettingUp(cost, now, got_to="running" if gpu.state is GpuState.RUNNING else "rented")
        case NotRented(why):
            return Over(now, DID_NOT_START if why is None else why, cost=None, gpu_until=now)
        case NeverBegun(why):
            return Gone(now, why, cost=None, gpu_until=now)
        case EndedByHand():
            return Over(now, None, cost=None, gpu_until=now)
        case Reached() | GpuSeen() | GpuNotListed() | GpuEnded() | CalledIn() | Charged() | TimePassed():
            return stage


def _after_setting_up(stage: SettingUp, happened: Happened, now: datetime) -> SettingUp | Live | Over:
    match happened:
        case Reached():
            return Live(replace(stage.cost, ready_at=now), now)
        case CalledIn(SessionNow(ended_ago=None)):
            return replace(stage, seen_at=now, not_listed_since=None, got_to="calling_in")
        case GpuSeen() | GpuNotListed():
            return _set_up_as_its_gpu_is(stage, happened, now)
        case CalledIn() | EndedByHand() | Charged() | TimePassed():
            return _set_up_while_it_may(stage, happened, now)
        case Rented() | NotRented() | NeverBegun() | GpuEnded():
            return stage


def _set_up_as_its_gpu_is(stage: SettingUp, happened: GpuSeen | GpuNotListed, now: datetime) -> SettingUp | Over:
    match happened:
        case GpuSeen(GpuState.RUNNING) if stage.got_to == "rented":
            return replace(stage, seen_at=now, not_listed_since=None, got_to="running")
        case GpuSeen():
            return replace(stage, seen_at=now, not_listed_since=None)
        case GpuNotListed(up_since):
            since = _left_out_since(stage, now, up_since=up_since)
            if now < since + LEFT_OUT_FOR:
                return replace(stage, not_listed_since=since)
            return Over(stage.seen_at, DID_NOT_START, stage.cost, gpu_until=now)


def _set_up_while_it_may(
    stage: SettingUp, happened: CalledIn | EndedByHand | Charged | TimePassed, now: datetime
) -> SettingUp | Over:
    ready_by = stage.cost.rented_at + _START_LIMIT
    match happened:
        case CalledIn(SessionNow(ended_ago=timedelta() as ended_ago)):
            return Over(now - ended_ago, DID_NOT_START, stage.cost, now + _LEAVES_WITHIN)
        case EndedByHand():
            return _set_up_no_more(stage, now, ended_at=now, why=None)
        case Charged(minutes_left) if minutes_left <= 0:
            return _set_up_no_more(stage, now, ended_at=now, why=_CREDITS_RAN_OUT)
        case TimePassed(up_since) if now >= max(ready_by, up_since + _HEARS_WITHIN):
            return _set_up_no_more(stage, now, ended_at=ready_by, why=_TOOK_TOO_LONG)
        case CalledIn() | Charged() | TimePassed():
            return stage


def _set_up_no_more(stage: SettingUp, now: datetime, *, ended_at: datetime, why: str | None) -> Over:
    return Over(_ran_until(stage.seen_at, ended_at=ended_at), why, stage.cost, gpu_until=now)


def _after_live(stage: Live, happened: Happened, now: datetime) -> Live | Leaving | Over:
    match happened:
        case CalledIn(said):
            return _live_as_it_says(stage, said, now)
        case GpuSeen() | GpuNotListed():
            return _live_as_its_gpu_is(stage, happened, now)
        case Charged(minutes_left) if minutes_left > 0:
            return replace(stage, credits_low=minutes_left <= _LOW_AT_MINUTES_LEFT)
        case Charged() | EndedByHand():
            return Leaving(stage.cost, stage.seen_at, asked_at=now)
        case Rented() | NotRented() | NeverBegun() | Reached() | GpuEnded() | TimePassed():
            return stage


def _live_as_it_says(stage: Live, said: SessionNow, now: datetime) -> Live | Over:
    cost = replace(stage.cost, haiku=said.haiku)
    if said.ended_ago is not None:
        return Over(now - said.ended_ago, None, cost, now + _LEAVES_WITHIN)
    return replace(stage, cost=cost, seen_at=now, not_listed_since=None)


def _live_as_its_gpu_is(stage: Live, happened: GpuSeen | GpuNotListed, now: datetime) -> Live | Over:
    if isinstance(happened, GpuSeen):
        return replace(stage, seen_at=now, not_listed_since=None)
    since = _left_out_since(stage, now, up_since=happened.up_since)
    is_gone = now >= since + LEFT_OUT_FOR
    return Over(stage.seen_at, None, stage.cost, now) if is_gone else replace(stage, not_listed_since=since)


def _after_leaving(stage: Leaving, happened: Happened, now: datetime) -> Leaving | Over:
    match happened:
        case CalledIn(said):
            cost, told_at = replace(stage.cost, haiku=said.haiku), stage.told_at or now
            if said.ended_ago is not None:
                return Over(min(now - said.ended_ago, stage.asked_at), None, cost, told_at + _LEAVES_WITHIN)
            return replace(stage, cost=cost, told_at=told_at)
        case TimePassed(up_since) if now >= _leaves_by(stage, up_since):
            ran_until = _ran_until(stage.seen_at, ended_at=stage.asked_at) if stage.told_at is None else stage.asked_at
            return Over(ran_until, None, stage.cost, gpu_until=now)
        case (
            (Rented() | NotRented() | NeverBegun() | Reached())
            | (GpuSeen() | GpuNotListed() | GpuEnded())
            | (EndedByHand() | Charged() | TimePassed())
        ):
            return stage


def _after_over(stage: Over, happened: Happened) -> Over | Gone:
    if isinstance(happened, GpuEnded):
        return Gone(stage.ended_at, stage.why, stage.cost, stage.gpu_until)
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
        case Over() | Gone():
            return stage.gpu_until


def unseen(stage: SettingUp | Live, now: datetime) -> bool:
    return now >= stage.seen_at + _LOOKED_AT_EVERY


def orders(stage: Stage, said: SessionNow) -> Orders | None:
    if isinstance(stage, Renting) and said.ended_ago is not None:
        return None
    return Orders(
        credits_low=isinstance(stage, Live) and stage.credits_low, end=isinstance(stage, Leaving | Over | Gone)
    )


def _ran_until(seen_at: datetime, *, ended_at: datetime) -> datetime:
    return ended_at if ended_at < seen_at + _LOOKED_AT_EVERY else seen_at


def _left_out_since(stage: SettingUp | Live, now: datetime, *, up_since: datetime) -> datetime:
    since = stage.not_listed_since
    return now if since is None or since < up_since else since


def _leaves_by(stage: Leaving, up_since: datetime) -> datetime:
    if stage.told_at is None:
        return max(stage.asked_at, up_since) + _HEARS_WITHIN
    return max(stage.told_at, up_since) + _LEAVES_WITHIN
