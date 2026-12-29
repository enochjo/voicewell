from dataclasses import replace
from datetime import datetime

from voicewell.front_desk.sessions.life import events
from voicewell.front_desk.sessions.life.facts import LEAVES_WITHIN, leaves_by, ran_until
from voicewell.front_desk.sessions.life.stages import AskedToEnd, Gone, Over, ToldToEnd


def after_asked_to_go[Leaving: AskedToEnd | ToldToEnd](
    stage: Leaving, happened: events.Happened, now: datetime
) -> AskedToEnd | ToldToEnd | Over:
    match happened:
        case events.CalledIn() | events.SaidItEnded() | events.TimePassed():
            match stage:
                case AskedToEnd():
                    return _after_asked_to_end(stage, happened, now)
                case ToldToEnd():
                    return _after_told_to_end(stage, happened, now)
        case (
            (events.Rented() | events.RentFailed() | events.RentRefused() | events.NeverBegun() | events.CodeFetched())
            | (events.GpuComesUp() | events.GpuRuns() | events.GpuNotListed() | events.LogRead() | events.GpuEnded())
            | (events.RentAsked() | events.Reached() | events.EndedByHand() | events.Charged())
        ):
            return stage


def _after_asked_to_end(
    stage: AskedToEnd, happened: events.CalledIn | events.SaidItEnded | events.TimePassed, now: datetime
) -> AskedToEnd | ToldToEnd | Over:
    match happened:
        case events.CalledIn(haiku):
            return ToldToEnd(replace(stage.cost, haiku=haiku), stage.asked_at, told_at=now)
        case events.SaidItEnded(haiku, ago):
            return Over(
                min(now - ago, stage.asked_at), None, replace(stage.cost, haiku=haiku), gpu_until=now + LEAVES_WITHIN
            )
        case events.TimePassed(up_since) if now >= leaves_by(stage, up_since):
            return Over(ran_until(stage.seen_at, ended_at=stage.asked_at), None, stage.cost, gpu_until=now)
        case events.TimePassed():
            return stage


def _after_told_to_end(
    stage: ToldToEnd, happened: events.CalledIn | events.SaidItEnded | events.TimePassed, now: datetime
) -> ToldToEnd | Over:
    match happened:
        case events.CalledIn(haiku):
            return replace(stage, cost=replace(stage.cost, haiku=haiku))
        case events.SaidItEnded(haiku, ago):
            cost = replace(stage.cost, haiku=haiku)
            return Over(min(now - ago, stage.asked_at), None, cost, gpu_until=stage.told_at + LEAVES_WITHIN)
        case events.TimePassed(up_since) if now >= leaves_by(stage, up_since):
            return Over(stage.asked_at, None, stage.cost, gpu_until=now)
        case events.TimePassed():
            return stage


def after_over(stage: Over, happened: events.Happened) -> Over | Gone:
    match happened:
        case events.GpuEnded():
            return Gone(stage.ended_at, stage.why, stage.cost, gpu_until=stage.gpu_until)
        case (
            (events.CalledIn() | events.SaidItEnded() | events.Reached() | events.EndedByHand() | events.Charged())
            | (events.TimePassed() | events.LogRead() | events.GpuNotListed() | events.GpuRuns() | events.GpuComesUp())
            | (
                events.CodeFetched()
                | events.NeverBegun()
                | events.RentRefused()
                | events.RentFailed()
                | events.Rented()
                | events.RentAsked()
            )
        ):
            return stage
