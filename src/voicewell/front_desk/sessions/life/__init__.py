from datetime import datetime

from voicewell.front_desk.sessions.life.ending import after_asked_to_go, after_over
from voicewell.front_desk.sessions.life.events import (
    CalledIn,
    Charged,
    CodeFetched,
    EndedByHand,
    GpuComesUp,
    GpuEnded,
    GpuNotListed,
    GpuRuns,
    Happened,
    LogRead,
    NeverBegun,
    Reached,
    RentAsked,
    Rented,
    RentFailed,
    RentRefused,
    SaidItEnded,
    TimePassed,
)
from voicewell.front_desk.sessions.life.facts import DID_NOT_START, STAYS_AFTER_FAILING
from voicewell.front_desk.sessions.life.live import after_live
from voicewell.front_desk.sessions.life.saved import stage_saved
from voicewell.front_desk.sessions.life.setting_up import (
    after_booting,
    after_nearly_ready,
    after_renting,
    after_to_rent,
    until_it_is_ready,
)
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
    ToRent,
)
from voicewell.front_desk.sessions.life.what_follows import (
    bill,
    bill_so_far,
    cost_known,
    is_live,
    is_on_its_way,
    is_over,
    is_unseen,
    its_gpu_may_go,
    may_join,
    may_rent,
    may_still_rent,
    next_look,
    orders,
    stray_may_go,
    takes_up_a_room,
    tells_why_it_failed,
    why_it_never_started,
)

__all__ = [
    "DID_NOT_START",
    "STAYS_AFTER_FAILING",
    "AskedToEnd",
    "Booting",
    "CalledIn",
    "Charged",
    "CodeFetched",
    "EndedByHand",
    "Gone",
    "GpuComesUp",
    "GpuEnded",
    "GpuNotListed",
    "GpuRuns",
    "Happened",
    "Live",
    "Loading",
    "LogRead",
    "NearlyReady",
    "NeverBegun",
    "Over",
    "Reached",
    "RentAsked",
    "RentFailed",
    "RentRefused",
    "Rented",
    "Renting",
    "SaidItEnded",
    "Stage",
    "TimePassed",
    "ToRent",
    "ToldToEnd",
    "after",
    "begun",
    "bill",
    "bill_so_far",
    "cost_known",
    "is_live",
    "is_on_its_way",
    "is_over",
    "is_unseen",
    "its_gpu_may_go",
    "may_join",
    "may_rent",
    "may_still_rent",
    "next_look",
    "orders",
    "stage_saved",
    "stray_may_go",
    "takes_up_a_room",
    "tells_why_it_failed",
    "why_it_never_started",
]


def begun() -> ToRent:
    return ToRent()


def after(stage: Stage, happened: Happened, now: datetime) -> Stage:
    then: Stage
    match stage:
        case ToRent():
            then = after_to_rent(stage, happened, now)
        case Renting():
            then = after_renting(stage, happened, now)
        case Booting():
            then = after_booting(stage, happened, now)
        case Loading():
            then = until_it_is_ready(stage, happened, now)
        case NearlyReady():
            then = after_nearly_ready(stage, happened, now)
        case Live():
            then = after_live(stage, happened, now)
        case AskedToEnd() | ToldToEnd():
            then = after_asked_to_go(stage, happened, now)
        case Over():
            then = after_over(stage, happened)
        case Gone():
            then = stage
    return then
