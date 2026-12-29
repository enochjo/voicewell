from datetime import datetime, timedelta

from voicewell.front_desk.sessions.life.stages import AskedToEnd, Booting, Live, Loading, NearlyReady, ToldToEnd

LOOKED_AT_EVERY = timedelta(minutes=1)
STAYS_AFTER_FAILING = LOOKED_AT_EVERY * 1.5
HEARS_WITHIN = timedelta(minutes=1)
LEAVES_WITHIN = timedelta(seconds=30)

DID_NOT_START = "The session couldn't start. Please try again."


def ran_until(seen_at: datetime, *, ended_at: datetime) -> datetime:
    return ended_at if ended_at < seen_at + LOOKED_AT_EVERY else seen_at


def left_out_since(stage: Booting | Loading | NearlyReady | Live, now: datetime, *, up_since: datetime) -> datetime:
    since = stage.not_listed_since
    return now if since is None or since < up_since else since


def leaves_by(stage: AskedToEnd | ToldToEnd, up_since: datetime) -> datetime:
    match stage:
        case AskedToEnd(asked_at=asked_at):
            return max(asked_at, up_since) + HEARS_WITHIN
        case ToldToEnd(told_at=told_at):
            return max(told_at, up_since) + LEAVES_WITHIN
