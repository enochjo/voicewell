from datetime import datetime, timedelta

from voicewell.front_desk.credits import SessionCost
from voicewell.front_desk.sessions.life import (
    LOOKED_AT_EVERY,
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
    leaves_by,
)
from voicewell.shared.desk_link import Orders, SessionNow

_ADDRESS_TRIED_EVERY = timedelta(seconds=2)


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


def is_on_its_way(stage: Stage) -> bool:
    match stage:
        case Renting() | Booting() | Loading() | NearlyReady():
            return True
        case Live() | AskedToEnd() | ToldToEnd() | Over() | Gone():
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


def cost_so_far(stage: Stage) -> SessionCost | None:
    match stage:
        case Booting(cost) | Loading(cost) | NearlyReady(cost) | Live(cost):
            return cost
        case Renting() | AskedToEnd() | ToldToEnd() | Over() | Gone():
            return None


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
