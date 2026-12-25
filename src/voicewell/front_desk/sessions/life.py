from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Literal

from voicewell.front_desk.credits.tabs import SessionCost
from voicewell.gpus import LEFT_OUT_FOR, LONGEST_RUN, GpuState, RentedGpu
from voicewell.shared.desk_link import Orders, SessionNow

START_LIMIT = timedelta(minutes=10)
ENDS_ITSELF_AFTER = LONGEST_RUN - timedelta(minutes=5)
LOOKED_AT_EVERY = timedelta(minutes=1)
LOOKED_FOR_EVERY = timedelta(seconds=10)
ADDRESS_TRIED_EVERY = timedelta(seconds=2)
HEARS_WITHIN = timedelta(minutes=1)
LEAVES_WITHIN = timedelta(seconds=30)
MAY_JOIN_FOR = timedelta(minutes=30)
LOW_AT_MINUTES_LEFT = 5

DID_NOT_START = "The session couldn't start. Please try again."
TOOK_TOO_LONG = f"The session wasn't ready within {START_LIMIT // timedelta(minutes=1)} minutes. Please try again."
CREDITS_RAN_OUT = "Your Credits ran out before the session was ready."


@dataclass(frozen=True)
class Renting:
    answer_lost_at: datetime | None = None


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


def rented(stage: Stage, now: datetime, gpu: RentedGpu) -> Stage:
    if not isinstance(stage, Renting):
        return stage
    cost = SessionCost(gpu.card, gpu.dollars_per_hour, gpu.rented_at, ready_at=None, haiku=None)
    return listed(SettingUp(cost, now), now, gpu.state)


def not_rented(stage: Stage, now: datetime, why: str) -> Stage:
    return _start_over(now, why) if isinstance(stage, Renting) else stage


def never_begun(now: datetime, why: str) -> Gone:
    return Gone(now, why, cost=None, gpu_until=now)


def answer_lost(stage: Stage, now: datetime) -> Stage:
    return Renting(now) if isinstance(stage, Renting) else stage


def code_fetched(stage: Stage, now: datetime) -> Stage:
    return listed(stage, now, GpuState.RUNNING)


def listed(stage: Stage, now: datetime, state: GpuState) -> Stage:
    match stage:
        case SettingUp(got_to="rented") if state is GpuState.RUNNING:
            return replace(stage, seen_at=now, not_listed_since=None, got_to="running")
        case SettingUp() | Live():
            return replace(stage, seen_at=now, not_listed_since=None)
        case Renting() | Leaving() | Over():
            return stage


def not_listed(stage: Stage, now: datetime, up_since: datetime) -> Stage:
    if not isinstance(stage, SettingUp | Live):
        return stage
    if stage.not_listed_since is None or stage.not_listed_since < up_since:
        return replace(stage, not_listed_since=now)
    if now < stage.not_listed_since + LEFT_OUT_FOR:
        return stage
    why = DID_NOT_START if isinstance(stage, SettingUp) else None
    return Over(stage.seen_at, why, stage.cost, gpu_until=now)


def called_in(stage: Stage, now: datetime, said: SessionNow) -> Stage:
    if said.ended_ago is not None:
        return _reported_its_end(stage, now, now - said.ended_ago, said)
    match stage:
        case SettingUp():
            return replace(stage, seen_at=now, not_listed_since=None, got_to="calling_in")
        case Live():
            return replace(stage, cost=replace(stage.cost, haiku=said.haiku), seen_at=now, not_listed_since=None)
        case Leaving():
            return replace(stage, cost=replace(stage.cost, haiku=said.haiku), told_at=stage.told_at or now)
        case Renting() | Over():
            return stage


def _reported_its_end(stage: Stage, now: datetime, ended_at: datetime, said: SessionNow) -> Stage:
    match stage:
        case SettingUp():
            return Over(ended_at, DID_NOT_START, stage.cost, now + LEAVES_WITHIN)
        case Live():
            return Over(ended_at, None, replace(stage.cost, haiku=said.haiku), now + LEAVES_WITHIN)
        case Leaving():
            cost = replace(stage.cost, haiku=said.haiku)
            return Over(min(ended_at, stage.asked_at), None, cost, (stage.told_at or now) + LEAVES_WITHIN)
        case Renting() | Over():
            return stage


def reached(stage: Stage, now: datetime) -> Stage:
    return Live(replace(stage.cost, ready_at=now), now) if isinstance(stage, SettingUp) else stage


def ended_by_hand(stage: Stage, now: datetime) -> Stage:
    match stage:
        case Renting():
            return _start_over(now, None)
        case SettingUp():
            return _set_up_no_more(stage, now, now, None)
        case Live():
            return Leaving(stage.cost, stage.seen_at, asked_at=now)
        case Leaving() | Over():
            return stage


def charged(stage: SettingUp | Live, now: datetime, minutes_left: int) -> Stage:
    match stage:
        case SettingUp():
            return stage if minutes_left > 0 else _set_up_no_more(stage, now, now, CREDITS_RAN_OUT)
        case Live():
            low = minutes_left <= LOW_AT_MINUTES_LEFT
            return replace(stage, credits_low=low) if minutes_left > 0 else ended_by_hand(stage, now)


def time_passed(stage: Stage, now: datetime, up_since: datetime) -> Stage:
    match stage:
        case Renting() if now >= max(stage.answer_lost_at or up_since, up_since) + LEFT_OUT_FOR:
            return _start_over(now, DID_NOT_START)
        case SettingUp() if now >= max(stage.cost.rented_at + START_LIMIT, up_since + HEARS_WITHIN):
            return _set_up_no_more(stage, now, stage.cost.rented_at + START_LIMIT, TOOK_TOO_LONG)
        case Leaving() if now >= _leaves_by(stage, up_since):
            ran_until = _ran_until(stage.seen_at, stage.asked_at) if stage.told_at is None else stage.asked_at
            return Over(ran_until, None, stage.cost, gpu_until=now)
        case Renting() | SettingUp() | Live() | Leaving() | Over():
            return stage


def gone(stage: Stage, now: datetime) -> Stage:
    assert isinstance(stage, Over), "only a session that is over loses its GPU"
    return Gone(stage.ended_at, stage.why, stage.cost, stage.gpu_until)


def next_look(stage: Stage, now: datetime, up_since: datetime) -> datetime:
    match stage:
        case Renting():
            return now + LOOKED_FOR_EVERY
        case SettingUp(got_to="calling_in") if not unseen(stage, now):
            return now + ADDRESS_TRIED_EVERY
        case SettingUp() | Live():
            return now + LOOKED_AT_EVERY if unseen(stage, now) else stage.seen_at + LOOKED_AT_EVERY
        case Leaving():
            return _leaves_by(stage, up_since)
        case Over():
            return stage.gpu_until


def unseen(stage: SettingUp | Live, now: datetime) -> bool:
    return now >= stage.seen_at + LOOKED_AT_EVERY


def orders(stage: Stage) -> Orders:
    return Orders(credits_low=isinstance(stage, Live) and stage.credits_low, end=isinstance(stage, Leaving | Over))


def may_be_joined(stage: Stage, now: datetime) -> bool:
    match stage:
        case Renting() | SettingUp():
            return False
        case Live() | Leaving():
            return True
        case Over():
            return stage.cost is not None and stage.cost.ready_at is not None and now < stage.ended_at + MAY_JOIN_FOR


def _start_over(now: datetime, why: str | None) -> Over:
    return Over(now, why, cost=None, gpu_until=now)


def _set_up_no_more(stage: SettingUp, now: datetime, ended_at: datetime, why: str | None) -> Over:
    return Over(_ran_until(stage.seen_at, ended_at), why, stage.cost, gpu_until=now)


def _ran_until(seen_at: datetime, ended_at: datetime) -> datetime:
    return ended_at if ended_at < seen_at + LOOKED_AT_EVERY else seen_at


def _leaves_by(stage: Leaving, up_since: datetime) -> datetime:
    if stage.told_at is None:
        return max(stage.asked_at, up_since) + HEARS_WITHIN
    return max(stage.told_at, up_since) + LEAVES_WITHIN
