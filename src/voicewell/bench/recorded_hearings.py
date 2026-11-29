"""Recorded hearings on the Home shelf (spec #58): each Test clip heard once through a recording Listener and kept,
one version per set of things that change what the models heard, and played from on the Mac in seconds, free."""

import asyncio
import hashlib
import json
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.playing import play
from voicewell.bench.test_clip_set import Recipe, Span, Stopped, TestClip, open_test_clips
from voicewell.hearing import (
    HeardWith,
    Listener,
    RecordedHearing,
    RecordingListener,
    Refused,
    Replay,
    Replayed,
    heard_with,
)
from voicewell.transcript import SavedLine

# Where the hearing versions each branch needs are noted, in a file named for the branch, with when a Bench run last
# saw the branch open.
IN_USE = "hearing-versions-in-use/"
# A hearing version used by neither main nor an open branch is deleted once it has gone this long unused (spec #58).
UNUSED_FOR = timedelta(days=30)
# Where hearings sit in the Bench's folder on the Home shelf: in a folder for each clip's audio and what it was heard
# with, one file for each set of beats and places asked.
HEARINGS = "recorded-hearings/"


@dataclass(frozen=True)
class Replaying:
    """A Test clip played from its Recorded hearing: the session's Transcript, how the replay went, and the kind of
    Card that heard it."""

    transcript: tuple[SavedLine, ...]
    replayed: Replayed
    card: str


@dataclass(frozen=True)
class Unheard:
    """A Test clip with no usable Recorded hearing, and why, in plain English, naming the clip and any Phone."""

    why: str


def record_hearings(
    scenarios: Sequence[Recipe],
    fingerprint: str,
    test_clips: Collection[str],
    shelf: HomeShelf,
    local_copies: Path,
    listener_for: Callable[[TestClip], Listener],
    card: str,
) -> Stopped | None:
    """Plays each Test clip named in `test_clips`, of `scenarios` in the set kept under `fingerprint`, opened as
    `open_test_clips` opens them, through a session that hears it through its own Listener from `listener_for`, on a
    Card of kind `card`, and keeps what was heard as the clip's Recorded hearing on `shelf` as soon as the clip is
    heard, one clip at a time. A hearing already kept, of the same audio heard with the same things at the same beats
    and places on the same kind of Card, is left as it is, so no branch's hearing ever replaces main's (ADR 46); one
    made on another kind of Card is kept beside it, so the Card noise can be measured (spec #58, story 64).
    Stopped, with nothing recorded, when the set can't be opened."""
    opened = open_test_clips(scenarios, fingerprint, test_clips, shelf, local_copies)
    if isinstance(opened, Stopped):
        return opened
    round_trips = {recipe.scenario: recipe.timing_check_round_trip_seconds for recipe in scenarios}
    for clip in opened.test_clips:
        recording = RecordingListener(listener_for(clip))
        asyncio.run(play(clip, recording, round_trips[clip.scenario]))
        hearing = RecordedHearing(heard_with(recording.builds), clip.audio, card, recording.kept())
        places = [[beat.phone, beat.beat, beat.place] for beat in hearing.beats]
        folder = _folder(clip, hearing.heard_with)
        name = f"{folder}{_fingerprint([places, card])}.json.gz"
        if name not in shelf.names(folder):
            shelf.put(name, hearing.written())
    return None


def replay(
    clip: TestClip,
    builds: tuple[str, ...],
    round_trip_seconds: Span,
    shelf: HomeShelf,
    card_kind: str | None,
    first_on: str | None,
) -> Replaying | Unheard:
    """Plays `clip` from a Recorded hearing on `shelf` made as a Listener with models at `builds` would hear it, on
    the kind of Card named `card_kind` when it names one: the first that replays of those made on the kind named
    `first_on`, when it names one, and then of the rest, each in the order they were first kept, so a run plays the
    same Card's hearing as the runs before it (spec #58, story 64). Unheard, with every version's refusal, when none
    does. A hearing is fetched only once every one tried before it has refused, or, when `first_on` names a kind, to
    learn its kind (#105)."""
    refusals = []
    for hearing in _in_turn(shelf, shelf.kept_at(_folder(clip, heard_with(builds))), first_on):
        if card_kind not in (None, hearing.card):
            continue
        answering = Replay(hearing)
        transcript, tapped = asyncio.run(play(clip, answering, round_trip_seconds))
        match answering.outcome():
            case Replayed() as replayed:
                return Replaying(transcript, replayed, hearing.card)
            case Refused(phone, why):
                refusals.append(f"{clip.name} {tapped[phone - 1]} {why}")
    if not refusals:
        return Unheard(
            f"{clip.name} has no Recorded hearing of its audio heard with today's model builds, window, Times heard "
            f"and converter{f' on a {card_kind}' if card_kind else ''}"
        )
    return Unheard("; ".join(refusals))


def _in_turn(shelf: HomeShelf, kept_at: Mapping[str, datetime], first_on: str | None) -> Iterator[RecordedHearing]:
    """Each hearing named in `kept_at`, fetched from `shelf` as it is reached: those made on the kind of Card named
    `first_on` first, when it names one, and then the rest, each in the order they were first kept."""
    later = []
    for name in sorted(kept_at, key=lambda name: (kept_at[name], name)):
        hearing = RecordedHearing.read(shelf.get(name))
        if first_on in (None, hearing.card):
            yield hearing
        else:
            later.append(hearing)
    yield from later


def clear_unused_hearing_versions(
    shelf: HomeShelf,
    clips: Sequence[TestClip],
    builds: tuple[str, ...],
    branch: str,
    open_branches: Collection[str],
    now: datetime,
) -> list[str]:
    """Notes on `shelf` that `branch` needs, as of `now`, the hearing version of each of `clips` that a Listener with
    models at `builds` would replay, and that every one of `open_branches`, main among them, still needs the versions
    noted for it. Then deletes every version that neither `branch` nor any of `open_branches` needs, once more than 30
    days have passed since a Bench run last saw any branch needing it, or since it was last kept. Returns the folder
    of each version deleted. Nothing is deleted for the Home shelf's size."""
    noted = {branch: sorted({_folder(clip, heard_with(builds)) for clip in clips})}
    last_needed: dict[str, datetime] = {}
    for name in shelf.names(IN_USE):
        note = json.loads(shelf.get(name))
        noted_for = name.removeprefix(IN_USE).removesuffix(".json")
        if noted_for in open_branches:
            noted.setdefault(noted_for, note["versions"])
            continue
        for version in note["versions"]:
            needed_at = datetime.fromisoformat(note["needed_at"])
            last_needed[version] = max(needed_at, last_needed.get(version, needed_at))
    for noted_for, versions in noted.items():
        shelf.put(
            f"{IN_USE}{noted_for}.json", json.dumps({"needed_at": now.isoformat(), "versions": versions}).encode()
        )
    needed = {version for versions in noted.values() for version in versions}
    files_of: dict[str, list[str]] = {}
    for name, kept_at in shelf.kept_at(HEARINGS).items():
        version = _version_of(name)
        files_of.setdefault(version, []).append(name)
        last_needed[version] = max(kept_at, last_needed.get(version, kept_at))
    deleted = sorted(
        version for version in files_of if version not in needed and now - last_needed[version] > UNUSED_FOR
    )
    for version in deleted:
        for name in files_of[version]:
            shelf.delete(name)
    return deleted


def _folder(clip: TestClip, heard_with: HeardWith) -> str:
    """The folder of the hearing version of `clip`'s audio heard with `heard_with`; `_version_of` reads it back."""
    return f"{HEARINGS}{clip.audio}/{_fingerprint(asdict(heard_with))}/"


def _version_of(name: str) -> str:
    """The folder, as `_folder` names it, of the hearing version holding the hearing kept under `name`."""
    return "/".join(name.split("/")[:3]) + "/"


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
