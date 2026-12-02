"""Fresh scores (ADR 46): every side's scores from Recorded hearings that replay, the stale or refused ones remade in
one Bench rental first, when renting is allowed."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, overload

from voicewell.bench.remaking import Order, Remade, Remaking
from voicewell.bench.replaying import (
    ClipResult,
    Kept,
    Played,
    Playing,
    Scores,
    Stale,
    TestClip,
    Unchanged,
    Unheard,
    Unlabelled,
    Unscored,
    WayOfHearing,
    scores,
)
from voicewell.bench.stopped import Stopped

__all__ = ["MAY_NOT_RENT", "Fresh", "FreshSide", "MayNotRent", "MayRent", "NotRemade", "fresh_scores"]

# How each side played each Test clip, by the side's name and then the clip's.
type Outcomes = dict[str, dict[str, ClipResult | Unheard | Unscored]]


@dataclass(frozen=True)
class MayRent:
    """Renting is allowed: stale Recorded hearings are remade in one rental through `remaking`, what each GPU left
    kept in the folder `logs`."""

    remaking: Remaking
    logs: Path


@dataclass(frozen=True)
class MayNotRent:
    """Renting isn't allowed, as on a Quick look (ADR 72): nothing is remade."""


MAY_NOT_RENT: Final = MayNotRent()


@dataclass(frozen=True)
class FreshSide:
    """One side's Test clips played, once their stale Recorded hearings were remade: how it `played` each clip, by the
    clip's name; what it `played_with`; how it is `kept`; how many of its clips the remake brought home,
    `clips_remade`; each way of hearing its clips were played from, `heard_from`, none when nothing was played; and
    every file of its code `loaded` to play them, as Replaying's `Played` holds it."""

    played: dict[str, ClipResult | Unheard | Unscored]
    played_with: dict[str, object]
    kept: Kept
    clips_remade: int
    heard_from: frozenset[WayOfHearing]
    loaded: frozenset[str]


@dataclass(frozen=True)
class Fresh:
    """Every side's Test clips played, once their stale Recorded hearings were remade: each side's, by its name; and
    the `remake`, None when no remake was needed."""

    sides: dict[str, FreshSide]
    remake: Remade | None


@dataclass(frozen=True)
class NotRemade:
    """Renting wasn't allowed, and some Test clips have no Recorded hearing that replays: `why`, on each side, each
    such clip has none."""

    why: str


@overload
def fresh_scores(
    playing: Playing, test_clips: Sequence[TestClip], may_rent: MayRent
) -> Fresh | Unchanged | Stopped: ...


@overload
def fresh_scores(
    playing: Playing, test_clips: Sequence[TestClip], may_rent: MayNotRent
) -> Fresh | NotRemade | Unchanged | Stopped: ...


def fresh_scores(
    playing: Playing, test_clips: Sequence[TestClip], may_rent: MayRent | MayNotRent
) -> Fresh | NotRemade | Unchanged | Stopped:
    """Every one of `test_clips` played on every one of `playing`'s sides, as Replaying's `scores` plays them;
    Unchanged, with nothing played, when the branch's code would play just what it was played with. A side left with a
    clip unheard isn't kept, so the next run plays it.

    Clips whose Recorded hearings Replaying finds stale, before anything plays, or that are refused once played, are
    remade in one rental as `may_rent` says, each by its own side's code, and Replaying is asked again (ADR 46). A clip
    the remake didn't bring home, having stopped at its quote, is left unheard, saying so, for the next run to remake,
    as is a clip first found refused once the clips found stale were remade. When `may_rent` is MAY_NOT_RENT: NotRemade, saying
    why each such clip has no hearing that replays, with nothing remade. Stopped, saying why, when a side can't be
    played, when the remake stops, or when a hearing it brought home still won't replay, saying where the GPUs' logs
    are."""
    sides = playing.sides
    every_name = [clip.name for clip in test_clips]
    asked = scores(playing, {side.name: every_name for side in sides})
    if isinstance(asked, Stopped | Unchanged):
        return asked
    if isinstance(asked, Stale):
        first: Outcomes = {side.name: {} for side in sides}
        heard_first: dict[str, frozenset[WayOfHearing]] = {side.name: frozenset() for side in sides}
        stale = asked.sides
        again = every_name
    else:
        first = {name: dict(side.clips) for name, side in asked.sides.items()}
        heard_first = {name: side.heard_from for name, side in asked.sides.items()}
        stale = {name: _unheard(outcomes) for name, outcomes in first.items()}
        if not any(stale.values()):
            return Fresh(
                {
                    name: FreshSide(first[name], side.played_with, asked.kept[name], 0, side.heard_from, side.loaded)
                    for name, side in asked.sides.items()
                },
                None,
            )
        # Each refused clip is played again on every side, so the branch's still follows main's Card.
        again = sorted({name for refused in stale.values() for name in refused})
    if isinstance(may_rent, MayNotRent):
        return NotRemade(_whys(stale))
    by_name = {clip.name: clip for clip in test_clips}
    orders = [Order(side.name, side.code(), [by_name[name] for name in stale[side.name]]) for side in sides]
    remade = may_rent.remaking.remake(playing.test_clip_set, orders, playing.card_kind, may_rent.logs)
    if isinstance(remade, Stopped):
        return Stopped(f"{_whys(stale)}. Remaking them stopped: {remade.reason}")
    brought_home = {side.name: names for side, names in zip(sides, remade.brought_home, strict=True)}
    return _after_the_remake(playing, first, heard_first, stale, again, brought_home, remade)


def _after_the_remake(
    playing: Playing,
    first: Outcomes,
    heard_first: Mapping[str, frozenset[WayOfHearing]],
    stale: Mapping[str, Mapping[str, Unheard]],
    again: Collection[str],
    brought_home: Mapping[str, Collection[str]],
    remade: Remade,
) -> Fresh | Stopped:
    """Each of `playing`'s sides once a remake of its `stale` Test clips, by its name, brought home those named in
    `brought_home`, as `remade` says: how it played each clip first, `first`, from the ways of hearing
    `heard_first`, with the clips named in `again` played again over it. A stale clip the remake didn't bring home is
    left unheard, saying so, for the next run to remake. Stopped, saying why and where the GPUs' logs are, when a hearing it brought home still won't replay."""
    played_again = _played_where_kept(playing, again)
    played = {side: first[side] | side_played.clips for side, side_played in played_again.sides.items()}
    still = {side: _unheard({name: played[side][name] for name in names}) for side, names in stale.items()}
    wont_replay = {
        side: {name: unheard for name, unheard in refused.items() if name in brought_home[side]}
        for side, refused in still.items()
    }
    if any(wont_replay.values()):
        return Stopped(remade.yet_wont_replay(_whys(wont_replay)))
    # A clip the remake didn't bring home stays unscored, and the next remake hears it. A remake that returns ran
    # every GPU's work to its end or to its quote, so only one that stopped at its quote leaves any.
    assert remade.receipt.stopped_at_its_quote or not any(still.values()), still
    for side, refused in still.items():
        played[side] |= {name: Unheard(remade.didnt_reach(name)) for name in refused}
    return Fresh(
        {
            side: FreshSide(
                played[side],
                side_played.played_with,
                Unlabelled() if _unheard(played[side]) else played_again.kept[side],
                len(stale[side]) - len(still[side]),
                heard_first[side] | side_played.heard_from,
                side_played.loaded,
            )
            for side, side_played in played_again.sides.items()
        },
        remade,
    )


def _unheard(outcomes: Mapping[str, ClipResult | Unheard | Unscored]) -> dict[str, Unheard]:
    """Each of `outcomes` that is Unheard, by its clip's name."""
    return {name: outcome for name, outcome in outcomes.items() if isinstance(outcome, Unheard)}


def _whys(unheard: Mapping[str, Mapping[str, Unheard]]) -> str:
    """Why each `unheard` Test clip, by its side's name and then its own, has no Recorded hearing that replays."""
    return "; ".join(f"on {side}, {clip.why}" for side, clips in unheard.items() for clip in clips.values())


def _played_where_kept(playing: Playing, names: Collection[str]) -> Scores:
    """How each of `playing`'s sides played the Test clips named in `names`, main's shown from `playing.kept` when one
    holds; each clip whose Recorded hearing is still stale on a side, as after a remake that stopped at its quote,
    Unheard there, saying why, and the rest played."""
    asked = scores(playing, {side.name: names for side in playing.sides})
    stale = asked.sides if isinstance(asked, Stale) else {}
    if stale:
        heard = {side: [name for name in names if name not in stale[side]] for side in stale}
        asked = scores(playing, heard)
    # Nothing is stale now, the set opened a moment ago, and Unchanged was ruled out before the remake.
    assert isinstance(asked, Scores), asked
    return Scores(
        {
            name: Played(side.played_with, side.clips | stale.get(name, {}), side.loaded, side.heard_from)
            for name, side in asked.sides.items()
        },
        asked.kept,
    )
