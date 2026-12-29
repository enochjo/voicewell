from dataclasses import replace
from datetime import datetime, timedelta

from voicewell.front_desk.sessions.life import events
from voicewell.front_desk.sessions.life.facts import (
    DID_NOT_START,
    HEARS_WITHIN,
    LEAVES_WITHIN,
    left_out_since,
    ran_until,
)
from voicewell.front_desk.sessions.life.stages import (
    Booting,
    Gone,
    Live,
    Loading,
    NearlyReady,
    Over,
    Renting,
    ToRent,
)
from voicewell.gpus import LEFT_OUT_FOR

_START_LIMIT = timedelta(minutes=10)
_TOOK_TOO_LONG = f"The session wasn't ready within {_START_LIMIT // timedelta(minutes=1)} minutes. Please try again."
_CREDITS_RAN_OUT = "Your Credits ran out before the session was ready."


def after_to_rent(stage: ToRent, happened: events.Happened, now: datetime) -> ToRent | Renting | Over | Gone:
    match happened:
        case events.RentAsked():
            return Renting()
        case events.RentFailed():
            return Over(now, DID_NOT_START, cost=None, gpu_until=now)
        case events.NeverBegun(why):
            return Gone(now, why, cost=None, gpu_until=now)
        case events.EndedByHand():
            return Over(now, None, cost=None, gpu_until=now)
        case (
            (events.TimePassed() | events.Charged() | events.Reached() | events.CalledIn() | events.SaidItEnded())
            | (events.Rented() | events.RentRefused() | events.CodeFetched() | events.LogRead() | events.GpuEnded())
            | (events.GpuComesUp() | events.GpuRuns() | events.GpuNotListed())
        ):
            return stage


def after_renting(stage: Renting, happened: events.Happened, now: datetime) -> Renting | Booting | Over:
    match happened:
        case events.Rented(cost):
            return Booting(cost, now)
        case events.RentFailed():
            return Over(now, DID_NOT_START, cost=None, gpu_until=now)
        case events.RentRefused(why):
            return Over(now, why, cost=None, gpu_until=now)
        case events.EndedByHand():
            return Over(now, None, cost=None, gpu_until=now)
        case (
            events.RentAsked()
            | events.NeverBegun()
            | events.CodeFetched()
            | events.GpuComesUp()
            | events.GpuRuns()
            | events.GpuNotListed()
            | events.LogRead()
            | events.GpuEnded()
        ) | (events.CalledIn() | events.SaidItEnded() | events.Reached() | events.Charged() | events.TimePassed()):
            return stage


def after_booting(stage: Booting, happened: events.Happened, now: datetime) -> Booting | Loading | NearlyReady | Over:
    match happened:
        case events.CodeFetched() | events.GpuRuns():
            return Loading(stage.cost, now)
        case (
            events.RentAsked()
            | events.Rented()
            | events.RentFailed()
            | events.RentRefused()
            | events.NeverBegun()
            | events.GpuComesUp()
            | events.GpuNotListed()
            | events.LogRead()
        ) | (
            events.GpuEnded()
            | events.CalledIn()
            | events.SaidItEnded()
            | events.Reached()
            | events.EndedByHand()
            | events.Charged()
            | events.TimePassed()
        ):
            return until_it_is_ready(stage, happened, now)


def after_nearly_ready(stage: NearlyReady, happened: events.Happened, now: datetime) -> NearlyReady | Live | Over:
    match happened:
        case events.Reached():
            return Live(replace(stage.cost, ready_at=now), now)
        case (
            events.RentAsked()
            | events.Rented()
            | events.RentFailed()
            | events.RentRefused()
            | events.NeverBegun()
            | events.CodeFetched()
            | events.GpuComesUp()
            | events.GpuRuns()
        ) | (
            (events.GpuNotListed() | events.LogRead() | events.GpuEnded() | events.CalledIn() | events.SaidItEnded())
            | (events.EndedByHand() | events.Charged() | events.TimePassed())
        ):
            return until_it_is_ready(stage, happened, now)


def until_it_is_ready[Waiting: Booting | Loading | NearlyReady](
    stage: Waiting, happened: events.Happened, now: datetime
) -> Waiting | NearlyReady | Over:
    match happened:
        case events.CalledIn():
            return NearlyReady(stage.cost, now)
        case events.GpuComesUp() | events.GpuRuns():
            return replace(stage, seen_at=now, not_listed_since=None)
        case events.GpuNotListed():
            return _left_out(stage, happened, now)
        case events.SaidItEnded() | events.EndedByHand() | events.Charged() | events.TimePassed():
            return _while_it_may(stage, happened, now)
        case (
            events.Rented() | events.RentFailed() | events.RentRefused() | events.NeverBegun() | events.CodeFetched()
        ) | (events.RentAsked() | events.LogRead() | events.GpuEnded() | events.Reached()):
            return stage


def _left_out[Waiting: Booting | Loading | NearlyReady](
    stage: Waiting, happened: events.GpuNotListed, now: datetime
) -> Waiting | Over:
    since = left_out_since(stage, now, up_since=happened.up_since)
    if now < since + LEFT_OUT_FOR:
        return replace(stage, not_listed_since=since)
    return Over(stage.seen_at, DID_NOT_START, stage.cost, gpu_until=now)


def _while_it_may[Waiting: Booting | Loading | NearlyReady](
    stage: Waiting,
    happened: events.SaidItEnded | events.EndedByHand | events.Charged | events.TimePassed,
    now: datetime,
) -> Waiting | Over:
    ready_by = stage.cost.rented_at + _START_LIMIT
    match happened:
        case events.SaidItEnded(ago=ago):
            return Over(now - ago, DID_NOT_START, stage.cost, gpu_until=now + LEAVES_WITHIN)
        case events.EndedByHand():
            return Over(ran_until(stage.seen_at, ended_at=now), None, stage.cost, gpu_until=now)
        case events.Charged(minutes_left) if minutes_left <= 0:
            return Over(ran_until(stage.seen_at, ended_at=now), _CREDITS_RAN_OUT, stage.cost, gpu_until=now)
        case events.TimePassed(up_since) if now >= max(ready_by, up_since + HEARS_WITHIN):
            return Over(ran_until(stage.seen_at, ended_at=ready_by), _TOOK_TOO_LONG, stage.cost, gpu_until=now)
        case events.Charged() | events.TimePassed():
            return stage
