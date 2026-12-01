"""Playing from Recorded hearings on the Home shelf (spec #58): where each Test clip's hearings are kept, one version per
set of things that change what the models heard, which of them are kept, and picking which of them a clip plays from
on the Mac, in seconds, free."""

import asyncio
import hashlib
import json
from collections.abc import Iterator, Mapping
from dataclasses import asdict, dataclass
from datetime import datetime

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.playing import play
from voicewell.bench.replaying.test_clip_set import Span, TestClip
from voicewell.hearing import HeardWith, RecordedHearing, Refused, Replay, Replayed, heard_with
from voicewell.transcript import SavedLine

# Where hearings sit in the Bench's folder on the Home shelf: in a folder for each clip's audio and what it was heard
# with, one file for each set of beats and places asked.
HEARINGS = "recorded-hearings/"
# ADR 76's limit on cost: a room of ROOM_PHONES Phones on one rented GPU at no more than DOLLARS_AN_HOUR_ALLOWED to
# the Host. Set here alone; the summary reads them from here.
ROOM_PHONES = 10
DOLLARS_AN_HOUR_ALLOWED = 1


@dataclass(frozen=True)
class PlayedBack:
    """A Test clip played from its Recorded hearing: the session's Transcript, how the replay went, the kind of Card
    that heard it, what a room of ROOM_PHONES Phones would cost an hour on one GPU of that kind, in dollars, from the
    Card's price and how much of its GPU the hearing used, or None when the hearing doesn't say (ADR 76), and the
    names of the clip's Phones in the order they
    tapped to record, as the Transcript numbers them from 1."""

    transcript: tuple[SavedLine, ...]
    replayed: Replayed
    card: str
    dollars_an_hour_for_a_room: float | None
    phones: tuple[str, ...]


@dataclass(frozen=True)
class Unheard:
    """A Test clip with no usable Recorded hearing, and why, in plain English, naming the clip and any Phone."""

    why: str


def unkept(clip: TestClip, builds: tuple[str, ...], shelf: HomeShelf, card_kind: str | None) -> Unheard | None:
    """Unheard, saying why, when `shelf` keeps no Recorded hearing of `clip` made as a Listener with models at `builds`
    would hear it, on the kind of Card named `card_kind` when it names one, so `replay` would have none to try; None
    when it keeps one. Nothing is played, and a hearing is fetched only when `card_kind` names a kind, to learn its
    kind, and only until one is of it."""
    kept_at = shelf.kept_at(_folder(clip, heard_with(builds)))
    # With no kind of Card named, any hearing kept will do, so none is fetched.
    if kept_at and (card_kind is None or next(_in_turn(shelf, kept_at, card_kind, card_kind), None) is not None):
        return None
    return _none_kept(clip, card_kind)


def replay(
    clip: TestClip,
    builds: tuple[str, ...],
    round_trip_seconds: Span,
    shelf: HomeShelf,
    card_kind: str | None,
    first_on: str | None,
) -> PlayedBack | Unheard:
    """Plays `clip` from a Recorded hearing on `shelf` made as a Listener with models at `builds` would hear it, on
    the kind of Card named `card_kind` when it names one: the first that replays of those made on the kind named
    `first_on`, when it names one, and then of the rest, each in the order they were first kept, so a run plays the
    same Card's hearing as the runs before it (spec #58, story 64). Unheard, as `unkept` says, when none is kept, or
    with every version's refusal, when none replays. A hearing is fetched only once every one tried before it has
    refused, or, when `first_on` names a kind, to learn its kind (#105)."""
    refusals = []
    for hearing in _in_turn(shelf, shelf.kept_at(_folder(clip, heard_with(builds))), card_kind, first_on):
        answering = Replay(hearing)
        transcript, tapped = asyncio.run(play(clip, answering, round_trip_seconds))
        match answering.outcome():
            case Replayed() as replayed:
                return PlayedBack(transcript, replayed, hearing.card, _dollars_an_hour_for_a_room(hearing), tapped)
            case Refused(phone, why):
                refusals.append(f"{clip.name} {tapped[phone - 1]} {why}")
    if not refusals:
        return _none_kept(clip, card_kind)
    return Unheard("; ".join(refusals))


def _dollars_an_hour_for_a_room(hearing: RecordedHearing) -> float | None:
    """What a room of ROOM_PHONES Phones would cost an hour on one GPU of the kind that made `hearing`: the Card's
    price for the share of its GPU that many Phones keep busy, each Phone as busy as the hearing's were; None when
    the hearing doesn't say how much of its GPU it used."""
    if hearing.dollars_per_hour is None or hearing.gpu_seconds_per_phone_second is None:
        return None
    return float(hearing.dollars_per_hour) * hearing.gpu_seconds_per_phone_second * ROOM_PHONES


def _none_kept(clip: TestClip, card_kind: str | None) -> Unheard:
    """`clip` Unheard for want of any Recorded hearing heard as today's code hears, on a `card_kind` if it names one."""
    return Unheard(
        f"{clip.name} has no Recorded hearing of its audio heard with today's model builds, window, Times heard "
        f"and converter{f' on a {card_kind}' if card_kind else ''}"
    )


def _in_turn(
    shelf: HomeShelf, kept_at: Mapping[str, datetime], card_kind: str | None, first_on: str | None
) -> Iterator[RecordedHearing]:
    """Each hearing named in `kept_at` made on the kind of Card named `card_kind`, or on any when it names none,
    fetched from `shelf` as it is reached: those made on the kind named `first_on` first, when it names one, and then
    the rest, each in the order they were first kept."""
    later = []
    for name in sorted(kept_at, key=lambda name: (kept_at[name], name)):
        hearing = RecordedHearing.read(shelf.get(name))
        if card_kind not in (None, hearing.card):
            continue
        if first_on in (None, hearing.card):
            yield hearing
        else:
            later.append(hearing)
    yield from later


def kept_name(clip: TestClip, hearing: RecordedHearing) -> str:
    """The name `hearing`, of `clip`, is kept under on the Home shelf: in its version's folder, as `hearing_folder`
    names it, one for each set of beats and places asked and kind of Card."""
    places = [[beat.phone, beat.beat, beat.place] for beat in hearing.beats]
    return f"{_folder(clip, hearing.heard_with)}{_fingerprint([places, hearing.card])}.json.gz"


def hearing_folder(clip: TestClip, builds: tuple[str, ...]) -> str:
    """The folder on the Home shelf of the hearing version of `clip`'s audio heard by a Listener with models at
    `builds`; `version_of` reads it back from the name of any hearing in it."""
    return _folder(clip, heard_with(builds))


def version_of(name: str) -> str:
    """The folder, as `hearing_folder` names it, of the hearing version holding the hearing kept under `name`."""
    return "/".join(name.split("/")[:3]) + "/"


def _folder(clip: TestClip, heard_with: HeardWith) -> str:
    return f"{HEARINGS}{clip.audio}/{_fingerprint(asdict(heard_with))}/"


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
