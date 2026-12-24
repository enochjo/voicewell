"""What happens to a session at each tap, call, answer and passing moment, and every wait and limit it is held to. All of it
is pure: given how the session stood and the time, each function answers how it stands now, unchanged when nothing follows."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Literal

from voicewell.front_desk.credits.tabs import SessionCost
from voicewell.gpus import LEFT_OUT_FOR, LONGEST_RUN, GpuState, RentedGpu
from voicewell.shared.desk_link import Orders, SessionNow

# How long a start may take before it fails: over twice the slowest measured, about 4 minutes.
START_LIMIT = timedelta(minutes=10)
# How long a session may run before it ends itself, well before RunPod stops its GPU. Guessed.
ENDS_ITSELF_AFTER = LONGEST_RUN - timedelta(minutes=5)
# How often a session is looked at, to charge for it, and RunPod asked of its GPU if it hasn't called since. Guessed.
LOOKED_AT_EVERY = timedelta(minutes=1)
# How often a GPU whose rental got no answer is looked for by its name. Guessed.
LOOKED_FOR_EVERY = timedelta(seconds=10)
# How often the address of a session that calls in is tried, while the Host pays and waits. Guessed.
ADDRESS_TRIED_EVERY = timedelta(seconds=2)
# How long a session that is to end has to call and hear so, though some of its calls, each 10 s apart, are lost. Guessed.
HEARS_WITHIN = timedelta(minutes=1)
# How long it then has to end, say so and save its last voices, before its GPU is ended. Voicewell pays for it. Guessed.
LEAVES_WITHIN = timedelta(seconds=30)
# How long after the end Guests may still become Members, from the page that says it ended.
MAY_JOIN_FOR = timedelta(minutes=30)
# A Host's Credits are low while they cover this many minutes or fewer.
LOW_AT_MINUTES_LEFT = 5

DID_NOT_START = "The session couldn't start. Please try again."
TOOK_TOO_LONG = f"The session wasn't ready within {START_LIMIT // timedelta(minutes=1)} minutes. Please try again."
CREDITS_RAN_OUT = "Your Credits ran out before the session was ready."


# The six stages of a session, each holding only what is true then. They are stored, so a field added needs a default.


@dataclass(frozen=True)
class Renting:
    """Its GPU is being rented. Once an answer is lost, since `answer_lost_at`, or the Front desk restarts, whether it was
    isn't known, and it is only looked for by its name."""

    answer_lost_at: datetime | None = None


@dataclass(frozen=True)
class SettingUp:
    """Its GPU is rented, and no Phone can reach the session yet. The two times are as in Live."""

    cost: SessionCost
    seen_at: datetime
    not_listed_since: datetime | None = None
    # How far it has got: its GPU runs, then the session on it calls in, so only its address is waited for.
    got_to: Literal["rented", "running", "calling_in"] = "rented"


@dataclass(frozen=True)
class Live:
    """Phones can be in it. It last called, or RunPod listed its GPU as running, at `seen_at`. Every answer from RunPod since
    `not_listed_since` was that it isn't."""

    cost: SessionCost
    seen_at: datetime
    not_listed_since: datetime | None = None
    credits_low: bool = False


@dataclass(frozen=True)
class Leaving:
    """It was live, last seen at `seen_at`, and is to end since `asked_at`, after which its Host pays for nothing. It was
    told so at `told_at`."""

    cost: SessionCost
    seen_at: datetime
    asked_at: datetime
    told_at: datetime | None = None


@dataclass(frozen=True)
class Over:
    """Its bill is closed: it ended at `ended_at`. `why`, in words for the Host, if its start failed. `cost` is None when the
    Host pays for no GPU, though one may have been rented all the same. Any there is has until `gpu_until`."""

    ended_at: datetime
    why: str | None
    cost: SessionCost | None
    gpu_until: datetime


@dataclass(frozen=True)
class Gone(Over):
    """Its GPU and its tunnel are gone too."""


type Stage = Renting | SettingUp | Live | Leaving | Over | Gone


# What renting its GPU came to.


def rented(stage: Stage, now: datetime, gpu: RentedGpu) -> Stage:
    """RunPod rented it `gpu`, or lists it by its name."""
    if not isinstance(stage, Renting):
        return stage
    cost = SessionCost(gpu.card, gpu.dollars_per_hour, gpu.rented_at, ready_at=None, haiku=None)
    return listed(SettingUp(cost, now), now, gpu.state)


def not_rented(stage: Stage, now: datetime, why: str) -> Stage:
    """It gets no GPU, for `why`, in words for its Host."""
    return _start_over(now, why) if isinstance(stage, Renting) else stage


def never_begun(now: datetime, why: str) -> Gone:
    """It is over as it is written down, for `why`, in words for its Host, with nothing asked of any supplier."""
    return Gone(now, why, cost=None, gpu_until=now)


def answer_lost(stage: Stage, now: datetime) -> Stage:
    """Whether RunPod rented it a GPU isn't known."""
    return Renting(now) if isinstance(stage, Renting) else stage


# What its GPU and the session on it show.


def code_fetched(stage: Stage, now: datetime) -> Stage:
    """Its GPU fetched our code, so runs."""
    return listed(stage, now, GpuState.RUNNING)


def listed(stage: Stage, now: datetime, state: GpuState) -> Stage:
    """RunPod lists its GPU, not stopped, in `state`."""
    match stage:
        case SettingUp(got_to="rented") if state is GpuState.RUNNING:
            return replace(stage, seen_at=now, not_listed_since=None, got_to="running")
        case SettingUp() | Live():
            return replace(stage, seen_at=now, not_listed_since=None)
        case Renting() | Leaving() | Over():
            return stage


def not_listed(stage: Stage, now: datetime, up_since: datetime) -> Stage:
    """RunPod says its GPU is stopped or not there, which it may say of one that runs. It is over once nothing has shown it
    running for LEFT_OUT_FOR from the first time the Front desk, up since `up_since`, was told so."""
    if not isinstance(stage, SettingUp | Live):
        return stage
    if stage.not_listed_since is None or stage.not_listed_since < up_since:
        return replace(stage, not_listed_since=now)
    if now < stage.not_listed_since + LEFT_OUT_FOR:
        return stage
    why = DID_NOT_START if isinstance(stage, SettingUp) else None
    return Over(stage.seen_at, why, stage.cost, gpu_until=now)


def called_in(stage: Stage, now: datetime, said: SessionNow) -> Stage:
    """The session called, saying `said`."""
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
    """Its address leads to it, so Phones can be let in."""
    return Live(replace(stage.cost, ready_at=now), now) if isinstance(stage, SettingUp) else stage


# What ends it from outside.


def ended_by_hand(stage: Stage, now: datetime) -> Stage:
    """Its Host or the owner ended it, or cancelled its start. Nobody is in one not yet live, so it is over at once."""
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
    """Its Host has paid for it by now, and their Credits cover `minutes_left` more whole minutes."""
    match stage:
        case SettingUp():
            return stage if minutes_left > 0 else _set_up_no_more(stage, now, now, CREDITS_RAN_OUT)
        case Live():
            low = minutes_left <= LOW_AT_MINUTES_LEFT
            return replace(stage, credits_low=low) if minutes_left > 0 else ended_by_hand(stage, now)


def time_passed(stage: Stage, now: datetime, up_since: datetime) -> Stage:
    """Nothing else may have happened to it, but a wait ran out. None for a call or RunPod's list counts from before
    `up_since`, when the Front desk last started, as it could take in neither."""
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
    """Its GPU and its tunnel were ended for sure."""
    assert isinstance(stage, Over), "only a session that is over loses its GPU"
    return Gone(stage.ended_at, stage.why, stage.cost, stage.gpu_until)


# What follows from how it stands.


def next_look(stage: Stage, now: datetime, up_since: datetime) -> datetime:
    """When it is to be looked at next, if nothing happens to it first."""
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
    """Whether nothing has shown it running since a look ago, so RunPod is to be asked."""
    return now >= stage.seen_at + LOOKED_AT_EVERY


def orders(stage: Stage) -> Orders:
    """What its call is answered."""
    return Orders(credits_low=isinstance(stage, Live) and stage.credits_low, end=isinstance(stage, Leaving | Over))


def may_be_joined(stage: Stage, now: datetime) -> bool:
    """Whether its Guests may become Members: once it was live, until a while after its end."""
    match stage:
        case Renting() | SettingUp():
            return False
        case Live() | Leaving():
            return True
        case Over():
            return stage.cost is not None and stage.cost.ready_at is not None and now < stage.ended_at + MAY_JOIN_FOR


def _start_over(now: datetime, why: str | None) -> Over:
    """A start whose Host pays for nothing. Its GPU, if one was rented all the same, isn't waited for."""
    return Over(now, why, cost=None, gpu_until=now)


def _set_up_no_more(stage: SettingUp, now: datetime, ended_at: datetime, why: str | None) -> Over:
    """A start that its Host pays for until `ended_at`. Nobody is in it, so its GPU isn't waited for."""
    return Over(_ran_until(stage.seen_at, ended_at), why, stage.cost, gpu_until=now)


def _ran_until(seen_at: datetime, ended_at: datetime) -> datetime:
    """Until when a session that was to end at `ended_at` ran, as far as anyone knows: one gone out of sight before may have
    been gone since it was last seen, so its Host pays no longer."""
    return ended_at if ended_at < seen_at + LOOKED_AT_EVERY else seen_at


def _leaves_by(stage: Leaving, up_since: datetime) -> datetime:
    """Until when it has to end and say so."""
    if stage.told_at is None:
        return max(stage.asked_at, up_since) + HEARS_WITHIN
    return max(stage.told_at, up_since) + LEAVES_WITHIN
