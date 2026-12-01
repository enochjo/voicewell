"""Fresh scores (ADR 46): every side's scores from Recorded hearings that replay, the stale or refused ones remade in
one Bench rental first, when renting is allowed."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, overload

from voicewell.bench.bench_rental import Receipt
from voicewell.bench.remaking import Order, Remaking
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
    clip's name; what it `played_with`; how it is `kept`; and how many of its clips the remake brought home,
    `clips_remade`."""

    played: dict[str, ClipResult | Unheard | Unscored]
    played_with: dict[str, object]
    kept: Kept
    clips_remade: int


@dataclass(frozen=True)
class Fresh:
    """Every side's Test clips played, once their stale Recorded hearings were remade: each side's, by its name; and
    the `remake`'s rental's receipt, None when no remake was needed."""

    sides: dict[str, FreshSide]
    remake: Receipt | None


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
    the remake didn't reach, having stopped at its quote, is left unheard, saying so, for the next run to remake, as is
    a clip first found refused once the clips found stale were remade. When `may_rent` is MAY_NOT_RENT: NotRemade, saying
    why each such clip has no hearing that replays, with nothing remade. Stopped, saying why, when a side can't be
    played, when the remake stops, or when a hearing it brought home still won't replay, saying where the GPUs' logs
    are."""
    sides = playing.sides
    every_name = [clip.name for clip in test_clips]
    asked = scores(playing, {side.name: every_name for side in sides})
    if isinstance(asked, Stopped | Unchanged):
        return asked
    if isinstance(asked, Stale):
        played: Outcomes = {side.name: {} for side in sides}
        played_with: dict[str, dict[str, object]] = {}
        stale = asked.sides
        again = every_name
    else:
        played = {name: dict(side.clips) for name, side in asked.sides.items()}
        played_with = {name: side.played_with for name, side in asked.sides.items()}
        stale = {name: _unheard(outcomes) for name, outcomes in played.items()}
        if not any(stale.values()):
            return Fresh(
                {name: FreshSide(played[name], played_with[name], asked.kept[name], 0) for name in played}, None
            )
        # Each refused clip is played again on every side, so the branch's still follows main's Card.
        again = sorted({name for refused in stale.values() for name in refused})
    if isinstance(may_rent, MayNotRent):
        return NotRemade(_whys(stale))
    logs = may_rent.logs
    by_name = {clip.name: clip for clip in test_clips}
    orders = [Order(side.code(), [by_name[name] for name in stale[side.name]]) for side in sides]
    receipt = may_rent.remaking.remake(playing.test_clip_set, orders, playing.card_kind, logs)
    if isinstance(receipt, Stopped):
        return Stopped(f"{_whys(stale)}. Remaking them stopped: {receipt.reason}")
    played_again = _played_where_kept(playing, again)
    for side_name, side_played in played_again.sides.items():
        played[side_name] |= side_played.clips
        played_with[side_name] = side_played.played_with
    still = {side: _unheard({name: played[side][name] for name in remade}) for side, remade in stale.items()}
    # A clip the remake didn't reach is refused just as before; one it brought home is refused anew.
    unreached = {
        side: [
            name for name, unheard in refused.items() if receipt.stopped_at_its_quote and unheard == stale[side][name]
        ]
        for side, refused in still.items()
    }
    brought_home = {
        side: {name: unheard for name, unheard in refused.items() if name not in unreached[side]}
        for side, refused in still.items()
    }
    if any(brought_home.values()):
        return Stopped(
            f"Recorded hearings just remade on rented GPUs, {receipt.spent()}, still won't replay on this machine: "
            f"{_whys(brought_home)}. {receipt.where_logs_are()}"
        )
    # Clips a remake stopped at its quote didn't reach stay unscored, and the next remake hears them.
    for side_name, unreached_here in unreached.items():
        played[side_name] |= {
            name: Unheard(
                f"{name} wasn't reached by the remake, which stopped at {receipt.its_quote()}; the next Bench run "
                "remakes it"
            )
            for name in unreached_here
        }
    kept_as = {
        side: Unlabelled() if _unheard(played[side]) else kept_now for side, kept_now in played_again.kept.items()
    }
    return Fresh(
        {
            side: FreshSide(played[side], played_with[side], kept_as[side], len(stale[side]) - len(still[side]))
            for side in played
        },
        receipt,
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
            name: Played(side.played_with, side.clips | stale.get(name, {}), side.loaded)
            for name, side in asked.sides.items()
        },
        asked.kept,
    )
