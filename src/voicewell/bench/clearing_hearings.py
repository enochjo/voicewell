"""Clearing Recorded hearings (spec #58): ways of hearing no branch has needed for 30 days let go of from the Hearings
shelf, which keeps the notes of which ways each branch needs and alone knows where hearings sit. The rule is here,
outside Replaying, so a change to it changes no side's label (ADR 72)."""

from collections.abc import Collection, Mapping
from datetime import datetime, timedelta

from voicewell.bench.replaying import HearingsShelf, WayOfHearing

# A way of hearing used by neither main nor an open branch is let go of once it has gone this long unused (spec #58).
UNUSED_FOR = timedelta(days=30)


def clear_unused_ways_of_hearing(
    hearings: HearingsShelf,
    played_from: Mapping[str, Collection[WayOfHearing]],
    open_branches: Collection[str],
    now: datetime,
) -> list[WayOfHearing]:
    """Notes on `hearings` that each branch of `played_from`, by its name, needs, as of `now`, the ways of hearing a
    Bench run's side of it actually played from, and that every one of `open_branches`, main among them, still needs
    the ways noted for it; a branch whose side played from none keeps what was noted for it. Then lets go of every way
    of hearing kept that no branch so noted needs, once more than 30 days have passed since a Bench run last saw any
    branch needing it, or since a hearing of it was last kept. Returns each way let go of. Nothing is let go of for the
    Home shelf's size."""
    noted = {branch: frozenset(ways) for branch, ways in played_from.items() if ways}
    last_needed: dict[WayOfHearing, datetime] = {}
    for note in hearings.in_use(open_branches):
        if note.branch is not None and note.branch in open_branches:
            noted.setdefault(note.branch, note.ways)
            continue
        for way in note.ways:
            last_needed[way] = max(note.needed_at, last_needed.get(way, note.needed_at))
    for branch, ways in noted.items():
        hearings.note_in_use(branch, ways, now)
    needed = {way for ways in noted.values() for way in ways}
    unused = sorted(
        way
        for way, kept_at in hearings.ways_kept().items()
        if way not in needed and now - max(kept_at, last_needed.get(way, kept_at)) > UNUSED_FOR
    )
    for way in unused:
        hearings.let_go(way)
    return unused
