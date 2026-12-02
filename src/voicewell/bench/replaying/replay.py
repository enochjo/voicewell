"""Replay from Recorded hearings on the Hearings shelf (spec #58): whether a Test clip's hearing is kept, and picking
which of those kept a clip plays from on the Mac, in seconds, free."""

import asyncio
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from voicewell.bench.replaying.hearings_shelf import HeardOn, HearingsShelf, KeptHearing, WayOfHearing
from voicewell.bench.replaying.test_clip_set import TestClip
from voicewell.hearing import Refused, Replay, Replayed
from voicewell.transcript import SavedLine

# ADR 100's limit on cost: a room of ROOM_PHONES Phones on one rented GPU at no more than DOLLARS_AN_HOUR_ALLOWED to
# the Host. Set here alone, where a played-back clip is priced; the cost Measure scores that price, and the summary
# holds it to the limit.
ROOM_PHONES = 10
DOLLARS_AN_HOUR_ALLOWED = 1


@dataclass(frozen=True)
class PlayedBack:
    """A Test clip played from its Recorded hearing: the session's Transcript, how the replay went, the kind of Card
    that heard it, what a room of ROOM_PHONES Phones would cost an hour on one GPU of that kind, in dollars, from the
    Card's price and how much of its GPU the hearing used (ADR 100), and the `way` of hearing it played from."""

    transcript: tuple[SavedLine, ...]
    replayed: Replayed
    card: str
    dollars_an_hour_for_a_room: float
    way: WayOfHearing


@dataclass(frozen=True)
class Unheard:
    """A Test clip with no usable Recorded hearing, and why, in plain English, naming the clip and any Phone."""

    why: str


def unkept(clip: TestClip, builds: tuple[str, ...], hearings: HearingsShelf, card_kind: str | None) -> Unheard | None:
    """Unheard, saying why, when `hearings` keeps no Recorded hearing of `clip` made as a Listener with models at
    `builds` would hear it, on the kind of Card named `card_kind` when it names one, so `replay` would have none to try;
    None when it keeps one. Nothing is played and no hearing fetched; what one was heard on is fetched only when
    `card_kind` names a kind, to learn its kind, and only until one is of it."""
    kept = hearings.kept_of(hearings.way_needed(clip, builds))
    # With no kind of Card named, any hearing kept will do, so nothing is fetched.
    if kept and (card_kind is None or next(_in_turn(kept, card_kind, card_kind), None) is not None):
        return None
    return _none_kept(clip, card_kind)


def replay(
    clip: TestClip,
    builds: tuple[str, ...],
    hearings: HearingsShelf,
    card_kind: str | None,
    first_on: str | None,
) -> PlayedBack | Unheard:
    """Plays `clip` from a Recorded hearing on `hearings` made as a Listener with models at `builds` would hear it, on
    the kind of Card named `card_kind` when it names one: the first that replays of those made on the kind named
    `first_on`, when it names one, and then of the rest, each in the order they were first kept, so a run plays the
    same Card's hearing as the runs before it (spec #58, story 64). Unheard, as `unkept` says, when none is kept, or
    with every hearing's refusal, when none replays. A hearing is fetched only once every one tried before it has
    refused (#105)."""
    refusals = []
    for kept, heard_on in _in_turn(hearings.kept_of(hearings.way_needed(clip, builds)), card_kind, first_on):
        replaying = Replay(kept.read())
        played = asyncio.run(clip.play(replaying))
        match replaying.outcome():
            case Replayed() as replayed:
                return PlayedBack(
                    played.transcript, replayed, heard_on.card.name, _dollars_an_hour_for_a_room(heard_on), kept.way
                )
            case Refused(phone, why):
                refusals.append(f"{clip.name} {phone} {why}")
    if not refusals:
        return _none_kept(clip, card_kind)
    return Unheard("; ".join(refusals))


def _dollars_an_hour_for_a_room(heard_on: HeardOn) -> float:
    """What a room of ROOM_PHONES Phones would cost an hour on one GPU of the kind a hearing was `heard_on`: the Card's
    price for the share of its GPU that many Phones keep busy, each Phone as busy as the hearing's were."""
    return float(heard_on.card.dollars_per_hour) * heard_on.gpu_seconds_per_phone_second * ROOM_PHONES


def _none_kept(clip: TestClip, card_kind: str | None) -> Unheard:
    """`clip` Unheard for want of any Recorded hearing heard as today's code hears, on a `card_kind` if it names one."""
    return Unheard(
        f"{clip.name} has no Recorded hearing of its audio heard with today's model builds, window, Times heard "
        f"and converter{f' on a {card_kind}' if card_kind else ''}"
    )


def _in_turn(
    kept: Sequence[KeptHearing], card_kind: str | None, first_on: str | None
) -> Iterator[tuple[KeptHearing, HeardOn]]:
    """Each of the `kept` hearings, which are in the order they were first kept, with what it was heard on, made on the
    kind of Card named `card_kind`, or on any when it names none: those made on the kind named `first_on` first, when it
    names one, and then the rest, each in the order they were first kept. What each was heard on is fetched as it is
    reached; the hearing itself never is."""
    later = []
    for each in kept:
        heard_on = each.heard_on()
        if card_kind not in (None, heard_on.card.name):
            continue
        if first_on in (None, heard_on.card.name):
            yield each, heard_on
        else:
            later.append((each, heard_on))
    yield from later
