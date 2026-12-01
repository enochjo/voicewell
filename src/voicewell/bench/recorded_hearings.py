"""Recorded hearings on the Home shelf (spec #58), made and cleared: each Test clip heard once through a recording
Listener and kept, one version per set of things that change what the models heard, and versions no branch has needed
for 30 days deleted. Replaying plays from them."""

import asyncio
import json
from collections.abc import Callable, Collection, Sequence
from datetime import datetime, timedelta
from pathlib import Path

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.stopped import Stopped
from voicewell.bench.replaying import (
    HEARINGS,
    Recipe,
    TestClip,
    hearing_folder,
    kept_name,
    open_test_clips,
    play,
    version_of,
)
from voicewell.hearing import Listener, RecordedHearing, RecordingListener, heard_with
from voicewell.renting import Card

# Where the hearing versions each branch needs are noted, in a file named for the branch, with when a Bench run last
# saw the branch open.
IN_USE = "hearing-versions-in-use/"
# A hearing version used by neither main nor an open branch is deleted once it has gone this long unused (spec #58).
UNUSED_FOR = timedelta(days=30)


def record_hearings(
    scenarios: Sequence[Recipe],
    fingerprint: str,
    test_clips: Collection[str],
    shelf: HomeShelf,
    local_copies: Path,
    listener_for: Callable[[TestClip], Listener],
    card: Card,
) -> Stopped | None:
    """Plays each Test clip named in `test_clips`, of `scenarios` in the set kept under `fingerprint`, opened as
    `open_test_clips` opens them, through a session that hears it through its own Listener from `listener_for`, on a
    `card`, and keeps what was heard as the clip's Recorded hearing on `shelf` as soon as the clip is heard, one clip
    at a time, with the Card's price and how much of its GPU the hearing used. A hearing already kept, of the same audio heard with the same things at the same beats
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
        hearing = RecordedHearing(
            heard_with(recording.builds),
            clip.audio,
            card.name,
            recording.kept(),
            card.dollars_per_hour,
            recording.gpu_seconds_per_phone_second(),
        )
        name = kept_name(clip, hearing)
        if name not in shelf.names(version_of(name)):
            shelf.put(name, hearing.written())
    return None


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
    noted = {branch: sorted({hearing_folder(clip, builds) for clip in clips})}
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
        version = version_of(name)
        files_of.setdefault(version, []).append(name)
        last_needed[version] = max(kept_at, last_needed.get(version, kept_at))
    deleted = sorted(
        version for version in files_of if version not in needed and now - last_needed[version] > UNUSED_FOR
    )
    for version in deleted:
        for name in files_of[version]:
            shelf.delete(name)
    return deleted
