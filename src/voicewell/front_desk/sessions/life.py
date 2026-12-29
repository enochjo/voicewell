from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Literal

from voicewell.front_desk.credits import SessionCost
from voicewell.gpus import LEFT_OUT_FOR, GpuState, RentedGpu
from voicewell.shared.desk_link import SessionNow
from voicewell.shared.wire import read_any_version

_START_LIMIT = timedelta(minutes=10)
LOOKED_AT_EVERY = timedelta(minutes=1)
STAYS_AFTER_FAILING = LOOKED_AT_EVERY * 1.5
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


type Stage = Renting | Booting | Loading | NearlyReady | Live | AskedToEnd | ToldToEnd | Over | Gone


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
class CodeFetched:
    pass


@dataclass(frozen=True)
class GpuSeen:
    state: GpuState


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


type _OfItsGpu = Rented | NotRented | CodeFetched | GpuSeen | GpuNotListed | LogRead | GpuEnded
type Happened = _OfItsGpu | NeverBegun | CalledIn | Reached | EndedByHand | Charged | TimePassed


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


def begun() -> Renting:
    return Renting()


def stage_saved(text: str) -> Stage:
    saved = read_any_version(text, Stage | SettingUp | Leaving)
    match saved:
        case SettingUp():
            return _setting_up_before(saved)
        case Leaving():
            return _leaving_before(saved)
        case (Renting() | Booting() | Loading() | NearlyReady() | Live()) | (
            AskedToEnd() | ToldToEnd() | Over() | Gone()
        ):
            return saved


def _setting_up_before(saved: SettingUp) -> Booting | Loading | NearlyReady:
    match saved.got_to:
        case "rented":
            return Booting(saved.cost, saved.seen_at, saved.not_listed_since)
        case "running":
            return Loading(saved.cost, saved.seen_at, saved.not_listed_since)
        case "calling_in":
            return NearlyReady(saved.cost, saved.seen_at, saved.not_listed_since)


def _leaving_before(saved: Leaving) -> AskedToEnd | ToldToEnd:
    asked_at, told_at = saved.asked_at, saved.told_at
    return (
        AskedToEnd(saved.cost, saved.seen_at, asked_at) if told_at is None else ToldToEnd(saved.cost, asked_at, told_at)
    )


def after(stage: Stage, happened: Happened, now: datetime) -> Stage:
    then: Stage
    match stage:
        case Renting():
            then = _after_renting(stage, happened, now)
        case Booting():
            then = _after_booting(stage, happened, now)
        case Loading():
            then = _until_it_is_ready(stage, happened, now)
        case NearlyReady():
            then = _after_nearly_ready(stage, happened, now)
        case Live():
            then = _after_live(stage, happened, now)
        case AskedToEnd():
            then = _after_asked_to_end(stage, happened, now)
        case ToldToEnd():
            then = _after_told_to_end(stage, happened, now)
        case Over():
            then = _after_over(stage, happened)
        case Gone():
            then = stage
    return then


def _after_renting(stage: Renting, happened: Happened, now: datetime) -> Renting | Booting | Loading | Over | Gone:
    match happened:
        case Rented(gpu):
            cost = SessionCost(gpu.card, gpu.dollars_per_hour, gpu.rented_at, ready_at=None, haiku=None)
            return Loading(cost, now) if gpu.state is GpuState.RUNNING else Booting(cost, now)
        case NotRented(why):
            return Over(now, DID_NOT_START if why is None else why, cost=None, gpu_until=now)
        case NeverBegun(why):
            return Gone(now, why, cost=None, gpu_until=now)
        case EndedByHand():
            return Over(now, None, cost=None, gpu_until=now)
        case (CodeFetched() | GpuSeen() | GpuNotListed() | LogRead() | GpuEnded()) | (
            CalledIn() | Reached() | Charged() | TimePassed()
        ):
            return stage


def _after_booting(stage: Booting, happened: Happened, now: datetime) -> Booting | Loading | NearlyReady | Over:
    match happened:
        case CodeFetched() | GpuSeen(GpuState.RUNNING):
            return Loading(stage.cost, now)
        case (Rented() | NotRented() | NeverBegun() | GpuSeen() | GpuNotListed() | LogRead() | GpuEnded()) | (
            CalledIn() | Reached() | EndedByHand() | Charged() | TimePassed()
        ):
            return _until_it_is_ready(stage, happened, now)


def _after_nearly_ready(stage: NearlyReady, happened: Happened, now: datetime) -> NearlyReady | Live | Over:
    match happened:
        case Reached():
            return Live(replace(stage.cost, ready_at=now), now)
        case (CalledIn() | EndedByHand() | Charged() | TimePassed() | CodeFetched()) | (
            Rented() | NotRented() | NeverBegun() | GpuSeen() | GpuNotListed() | LogRead() | GpuEnded()
        ):
            return _until_it_is_ready(stage, happened, now)


def _until_it_is_ready[Waiting: Booting | Loading | NearlyReady](
    stage: Waiting, happened: Happened, now: datetime
) -> Waiting | NearlyReady | Over:
    match happened:
        case CalledIn(SessionNow(ended_ago=None)):
            return NearlyReady(stage.cost, now)
        case GpuSeen() | GpuNotListed():
            return _set_up_as_its_gpu_is(stage, happened, now)
        case CalledIn() | EndedByHand() | Charged() | TimePassed():
            return _set_up_while_it_may(stage, happened, now)
        case Rented() | NotRented() | NeverBegun() | CodeFetched() | LogRead() | GpuEnded() | Reached():
            return stage


def _set_up_as_its_gpu_is[Waiting: Booting | Loading | NearlyReady](
    stage: Waiting, happened: GpuSeen | GpuNotListed, now: datetime
) -> Waiting | Over:
    match happened:
        case GpuSeen():
            return replace(stage, seen_at=now, not_listed_since=None)
        case GpuNotListed(up_since):
            since = _left_out_since(stage, now, up_since=up_since)
            if now < since + LEFT_OUT_FOR:
                return replace(stage, not_listed_since=since)
            return Over(stage.seen_at, DID_NOT_START, stage.cost, gpu_until=now)


def _set_up_while_it_may[Waiting: Booting | Loading | NearlyReady](
    stage: Waiting, happened: CalledIn | EndedByHand | Charged | TimePassed, now: datetime
) -> Waiting | Over:
    ready_by = stage.cost.rented_at + _START_LIMIT
    match happened:
        case CalledIn(SessionNow(ended_ago=timedelta() as ended_ago)):
            return Over(now - ended_ago, DID_NOT_START, stage.cost, now + _LEAVES_WITHIN)
        case EndedByHand():
            return Over(_ran_until(stage.seen_at, ended_at=now), None, stage.cost, gpu_until=now)
        case Charged(minutes_left) if minutes_left <= 0:
            return Over(_ran_until(stage.seen_at, ended_at=now), _CREDITS_RAN_OUT, stage.cost, gpu_until=now)
        case TimePassed(up_since) if now >= max(ready_by, up_since + _HEARS_WITHIN):
            return Over(_ran_until(stage.seen_at, ended_at=ready_by), _TOOK_TOO_LONG, stage.cost, gpu_until=now)
        case CalledIn() | Charged() | TimePassed():
            return stage


def _after_live(stage: Live, happened: Happened, now: datetime) -> Live | AskedToEnd | Over:
    match happened:
        case CalledIn(said):
            return _live_as_it_says(stage, said, now)
        case GpuSeen() | GpuNotListed():
            return _live_as_its_gpu_is(stage, happened, now)
        case Charged(minutes_left) if minutes_left > 0:
            return replace(stage, credits_low=minutes_left <= _LOW_AT_MINUTES_LEFT)
        case Charged() | EndedByHand():
            return AskedToEnd(stage.cost, stage.seen_at, asked_at=now)
        case (Rented() | NotRented() | NeverBegun() | CodeFetched()) | (
            LogRead() | GpuEnded() | Reached() | TimePassed()
        ):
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


def _after_asked_to_end(stage: AskedToEnd, happened: Happened, now: datetime) -> AskedToEnd | ToldToEnd | Over:
    match happened:
        case CalledIn(SessionNow(haiku, None)):
            return ToldToEnd(replace(stage.cost, haiku=haiku), stage.asked_at, told_at=now)
        case CalledIn(SessionNow(haiku, timedelta() as ended_ago)):
            ended_at = min(now - ended_ago, stage.asked_at)
            return Over(ended_at, None, replace(stage.cost, haiku=haiku), now + _LEAVES_WITHIN)
        case TimePassed(up_since) if now >= leaves_by(stage, up_since):
            return Over(_ran_until(stage.seen_at, ended_at=stage.asked_at), None, stage.cost, gpu_until=now)
        case (Rented() | NotRented() | NeverBegun() | CodeFetched() | GpuSeen() | GpuNotListed() | LogRead()) | (
            GpuEnded() | CalledIn() | Reached() | EndedByHand() | Charged() | TimePassed()
        ):
            return stage


def _after_told_to_end(stage: ToldToEnd, happened: Happened, now: datetime) -> ToldToEnd | Over:
    match happened:
        case CalledIn(SessionNow(haiku, ended_ago)):
            cost = replace(stage.cost, haiku=haiku)
            if ended_ago is None:
                return replace(stage, cost=cost)
            return Over(min(now - ended_ago, stage.asked_at), None, cost, stage.told_at + _LEAVES_WITHIN)
        case TimePassed(up_since) if now >= leaves_by(stage, up_since):
            return Over(stage.asked_at, None, stage.cost, gpu_until=now)
        case (Rented() | NotRented() | NeverBegun() | CodeFetched() | GpuSeen() | GpuNotListed() | LogRead()) | (
            GpuEnded() | Reached() | EndedByHand() | Charged() | TimePassed()
        ):
            return stage


def _after_over(stage: Over, happened: Happened) -> Over | Gone:
    match happened:
        case GpuEnded():
            return Gone(stage.ended_at, stage.why, stage.cost, stage.gpu_until)
        case (Rented() | NotRented() | NeverBegun() | CodeFetched() | GpuSeen() | GpuNotListed()) | (
            LogRead() | CalledIn() | Reached() | EndedByHand() | Charged() | TimePassed()
        ):
            return stage


def _ran_until(seen_at: datetime, *, ended_at: datetime) -> datetime:
    return ended_at if ended_at < seen_at + LOOKED_AT_EVERY else seen_at


def _left_out_since(stage: Booting | Loading | NearlyReady | Live, now: datetime, *, up_since: datetime) -> datetime:
    since = stage.not_listed_since
    return now if since is None or since < up_since else since


def leaves_by(stage: AskedToEnd | ToldToEnd, up_since: datetime) -> datetime:
    match stage:
        case AskedToEnd(asked_at=asked_at):
            return max(asked_at, up_since) + _HEARS_WITHIN
        case ToldToEnd(told_at=told_at):
            return max(told_at, up_since) + _LEAVES_WITHIN
