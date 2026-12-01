"""Recorded hearings on the Hearings shelf (spec #58), made and cleared: each Test clip heard once through a recording
Listener and kept, one way of hearing per set of things that change what the models heard, and ways no branch has
needed for 30 days let go of. Replaying plays from them. Clearing is here, outside Replaying, so a change to its rule
changes no side's label (ADR 72)."""

import asyncio
import json
from collections.abc import Callable, Collection, Sequence
from datetime import datetime, timedelta

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying import HeardOn, HearingsShelf, TestClip, TestClipSet, WayOfHearing, play
from voicewell.hearing import Listener, RecordedHearing, RecordingListener, heard_with
from voicewell.renting import Card

# Where the ways of hearing each branch needs are noted, in a file named for the branch, with when a Bench run last
# saw the branch open. A note lists them as "versions", as notes written before ways of hearing were named do.
IN_USE = "hearing-versions-in-use/"
# A hearing version used by neither main nor an open branch is deleted once it has gone this long unused (spec #58).
UNUSED_FOR = timedelta(days=30)


def record_hearings(
    test_clip_set: TestClipSet,
    test_clips: Collection[str],
    shelf: HomeShelf,
    listener_for: Callable[[TestClip], Listener],
    card: Card,
) -> None:
    """Plays each Test clip named in `test_clips`, of `test_clip_set`, through a session that hears it through its own
    Listener from `listener_for`, on a `card`, and keeps what was heard as the clip's Recorded hearing on the Hearings
    shelf of `shelf` as soon as the clip is heard, one clip at a time, with the Card's price and how much of its GPU
    the hearing used, unless one like it is already kept, as `HearingsShelf.keep` keeps it, so the Card noise can be
    measured (spec #58, story 64)."""
    hearings = HearingsShelf(shelf)
    clips = list(test_clip_set.test_clips_named(test_clips))
    while clips:
        # Each clip is let go of once kept, as its Phones keep the audio they read to be heard, 11.5 MB a Phone of a
        # 2-minute clip, rather than hold every clip's at once.
        clip = clips.pop(0)
        recording = RecordingListener(listener_for(clip))
        asyncio.run(play(clip, recording))
        hearings.keep(
            RecordedHearing(heard_with(recording.builds), clip.audio, recording.kept()),
            HeardOn(card.name, card.dollars_per_hour, recording.gpu_seconds_per_phone_second()),
        )


def clear_unused_ways_of_hearing(
    shelf: HomeShelf,
    clips: Sequence[TestClip],
    builds: tuple[str, ...],
    branch: str,
    open_branches: Collection[str],
    now: datetime,
) -> list[WayOfHearing]:
    """Notes on `shelf` that `branch` needs, as of `now`, the way of hearing each of `clips` that a Listener with
    models at `builds` would replay, and that every one of `open_branches`, main among them, still needs the ways
    noted for it. Then lets go of every way of hearing on the Hearings shelf that neither `branch` nor any of
    `open_branches` needs, once more than 30 days have passed since a Bench run last saw any branch needing it, or since
    a hearing of it was last kept. Returns each way let go of. Nothing is let go of for the Home shelf's size."""
    hearings = HearingsShelf(shelf)
    noted = {branch: sorted({hearings.way_needed(clip, builds) for clip in clips})}
    last_needed: dict[WayOfHearing, datetime] = {}
    for name in shelf.names(IN_USE):
        note = json.loads(shelf.get(name))
        noted_for = name.removeprefix(IN_USE).removesuffix(".json")
        if noted_for in open_branches:
            noted.setdefault(noted_for, note["versions"])
            continue
        for way in note["versions"]:
            needed_at = datetime.fromisoformat(note["needed_at"])
            last_needed[way] = max(needed_at, last_needed.get(way, needed_at))
    for noted_for, ways in noted.items():
        shelf.put(f"{IN_USE}{noted_for}.json", json.dumps({"needed_at": now.isoformat(), "versions": ways}).encode())
    needed = {way for ways in noted.values() for way in ways}
    unused = sorted(
        way
        for way, kept_at in hearings.ways_kept().items()
        if way not in needed and now - max(kept_at, last_needed.get(way, kept_at)) > UNUSED_FOR
    )
    for way in unused:
        hearings.let_go(way)
    return unused
