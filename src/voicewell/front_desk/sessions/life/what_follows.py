from dataclasses import dataclass
from datetime import datetime, timedelta

from voicewell.front_desk.credits import SessionCost
from voicewell.front_desk.sessions.life.facts import LOOKED_AT_EVERY, leaves_by
from voicewell.front_desk.sessions.life.stages import (
    AskedToEnd,
    Booting,
    Gone,
    Live,
    Loading,
    NearlyReady,
    Over,
    Renting,
    Stage,
    ToldToEnd,
)
from voicewell.shared.desk_link import Orders, SessionNow

_ADDRESS_TRIED_EVERY = timedelta(seconds=2)


@dataclass(frozen=True)
class Bill:
    cost: SessionCost
    ended_at: datetime


def next_look(stage: Stage, now: datetime, *, up_since: datetime) -> datetime | None:
    match stage:
        case Renting():
            return now
        case NearlyReady() if not is_unseen(stage, now):
            return now + _ADDRESS_TRIED_EVERY
        case Booting() | Loading() | NearlyReady() | Live():
            return now + LOOKED_AT_EVERY if is_unseen(stage, now) else stage.seen_at + LOOKED_AT_EVERY
        case AskedToEnd() | ToldToEnd():
            return leaves_by(stage, up_since)
        case Over():
            return stage.gpu_until
        case Gone():
            return None


def is_unseen(stage: Stage, now: datetime) -> bool:
    match stage:
        case Booting(seen_at=seen_at) | Loading(seen_at=seen_at) | NearlyReady(seen_at=seen_at) | Live(seen_at=seen_at):
            return now >= seen_at + LOOKED_AT_EVERY
        case Renting() | AskedToEnd() | ToldToEnd() | Over() | Gone():
            return False


def its_gpu_may_go(stage: Stage, now: datetime) -> bool:
    match stage:
        case Over(gpu_until=gpu_until):
            return now >= gpu_until
        case (Renting() | Booting() | Loading() | NearlyReady() | Live()) | (AskedToEnd() | ToldToEnd() | Gone()):
            return False


def may_still_rent(stage: Stage) -> bool:
    match stage:
        case Renting():
            return True
        case (Booting() | Loading() | NearlyReady() | Live()) | (AskedToEnd() | ToldToEnd() | Over() | Gone()):
            return False


def is_on_its_way(stage: Stage) -> bool:
    match stage:
        case Renting() | Booting() | Loading() | NearlyReady():
            return True
        case Live() | AskedToEnd() | ToldToEnd() | Over() | Gone():
            return False


def takes_up_a_room(stage: Stage) -> bool:
    match stage:
        case Renting() | Booting() | Loading() | NearlyReady() | Live():
            return True
        case AskedToEnd() | ToldToEnd() | Over() | Gone():
            return False


def is_live(stage: Stage) -> bool:
    match stage:
        case Live():
            return True
        case Renting() | Booting() | Loading() | NearlyReady() | AskedToEnd() | ToldToEnd() | Over() | Gone():
            return False


def is_over(stage: Stage) -> bool:
    match stage:
        case Over() | Gone():
            return True
        case Renting() | Booting() | Loading() | NearlyReady() | Live() | AskedToEnd() | ToldToEnd():
            return False


def why_it_never_started(stage: Stage) -> str | None:
    match stage:
        case Over(why=why) | Gone(why=why):
            return why
        case (Renting() | Booting() | Loading() | NearlyReady() | Live()) | (AskedToEnd() | ToldToEnd()):
            return None


def cost_so_far(stage: Stage) -> SessionCost | None:
    match stage:
        case Booting(cost) | Loading(cost) | NearlyReady(cost) | Live(cost):
            return cost
        case Renting() | AskedToEnd() | ToldToEnd() | Over() | Gone():
            return None


def bill(stage: Stage) -> Bill | None:
    match stage:
        case Over(ended_at, _, SessionCost() as cost) | Gone(ended_at, _, SessionCost() as cost):
            return Bill(cost, ended_at)
        case (Renting() | Booting() | Loading() | NearlyReady() | Live()) | (
            AskedToEnd() | ToldToEnd() | Over() | Gone()
        ):
            return None


def cost_known(stage: Stage) -> SessionCost | None:
    match stage:
        case Renting():
            return None
        case (Booting(cost) | Loading(cost) | NearlyReady(cost) | Live(cost) | AskedToEnd(cost) | ToldToEnd(cost)) | (
            Over(cost=cost) | Gone(cost=cost)
        ):
            return cost


def tells_why_it_failed(stage: Stage) -> bool:
    match stage:
        case Booting() | Loading() | NearlyReady():
            return True
        case Over(cost=cost):
            return cost is not None and cost.ready_at is None
        case Renting() | Live() | AskedToEnd() | ToldToEnd() | Gone():
            return False


def orders(stage: Stage, said: SessionNow) -> Orders | None:
    match stage:
        case Renting():
            return None if said.ended_ago is not None else Orders(credits_low=False, end=False)
        case Booting() | Loading() | NearlyReady():
            return Orders(credits_low=False, end=False)
        case Live(credits_low=credits_low):
            return Orders(credits_low, end=False)
        case AskedToEnd() | ToldToEnd() | Over() | Gone():
            return Orders(credits_low=False, end=True)
