from dataclasses import replace
from datetime import datetime

from voicewell.front_desk.sessions.life import events
from voicewell.front_desk.sessions.life.facts import LEAVES_WITHIN, left_out_since
from voicewell.front_desk.sessions.life.stages import AskedToEnd, Live, Over
from voicewell.gpus import LEFT_OUT_FOR

_LOW_AT_MINUTES_LEFT = 5


def after_live(stage: Live, happened: events.Happened, now: datetime) -> Live | AskedToEnd | Over:
    match happened:
        case events.CalledIn(haiku):
            return replace(stage, cost=replace(stage.cost, haiku=haiku), seen_at=now, not_listed_since=None)
        case events.SaidItEnded(haiku, ago):
            return Over(now - ago, None, replace(stage.cost, haiku=haiku), gpu_until=now + LEAVES_WITHIN)
        case events.GpuComesUp() | events.GpuRuns():
            return replace(stage, seen_at=now, not_listed_since=None)
        case events.GpuNotListed():
            return _left_out(stage, happened, now)
        case events.Charged(minutes_left) if minutes_left > 0:
            return replace(stage, credits_low=minutes_left <= _LOW_AT_MINUTES_LEFT)
        case events.Charged() | events.EndedByHand():
            return AskedToEnd(stage.cost, stage.seen_at, asked_at=now)
        case (
            events.Rented() | events.RentFailed() | events.RentRefused() | events.NeverBegun() | events.CodeFetched()
        ) | (events.RentAsked() | events.LogRead() | events.GpuEnded() | events.Reached() | events.TimePassed()):
            return stage


def _left_out(stage: Live, happened: events.GpuNotListed, now: datetime) -> Live | Over:
    since = left_out_since(stage, now, up_since=happened.up_since)
    if now < since + LEFT_OUT_FOR:
        return replace(stage, not_listed_since=since)
    return Over(stage.seen_at, None, stage.cost, gpu_until=now)
