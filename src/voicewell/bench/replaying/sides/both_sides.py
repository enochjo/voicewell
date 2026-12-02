"""Both sides' scores (ADR 141): the branch's side and main's beside it, played on the Test clips from Recorded hearings
that replay, the stale or refused ones remade in one Bench rental first, when renting is allowed; main's played from
its own copy of the code, or reused from main's newest result."""

import contextlib
import dataclasses
from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, overload

from voicewell.bench.replaying.hearings_shelf import WayOfHearing
from voicewell.bench.replaying.measures import ClipResult, Unscored
from voicewell.bench.replaying.remaking import Order, Remade, Remaking
from voicewell.bench.replaying.replay import Unheard
from voicewell.bench.replaying.sides.playing import (
    MAIN,
    Kept,
    MainsCode,
    NoMainsResult,
    NotKept,
    Played,
    Playing,
    Reused,
    Scores,
    Side,
    Stale,
    scores,
)
from voicewell.bench.replaying.test_clip_set import TestClip, TestClipSet
from voicewell.bench.replaying.turns import TurnToPlay
from voicewell.bench.bench_rental import Stopped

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
    """Renting isn't allowed, as on a Quick look (ADR 142): nothing is remade."""


MAY_NOT_RENT: Final = MayNotRent()


@dataclass(frozen=True)
class SideScores:
    """One side's Test clips played, once their stale Recorded hearings were remade: how it `played` each clip, by the
    clip's name; what it `played_with`; how it is `kept`; how many of its clips the remake brought home,
    `clips_remade`; and each way of hearing its clips were played from, `heard_from`, none when nothing was played."""

    played: dict[str, ClipResult | Unheard | Unscored]
    played_with: dict[str, object]
    kept: Kept
    clips_remade: int
    heard_from: frozenset[WayOfHearing]


@dataclass(frozen=True)
class BothSides:
    """The Test clips played on this run's side and on main's beside it, or on main's alone on main, once their stale
    Recorded hearings were remade: each side's, by its name, main's under MAIN; the `remake`, None when no remake was needed; and why main was played, `mains_played_because`, when it
    was for want of a main's newest result to reuse, None otherwise."""

    sides: dict[str, SideScores]
    remake: Remade | None
    mains_played_because: NoMainsResult | None


@dataclass(frozen=True)
class NotRemade:
    """Renting wasn't allowed, and some Test clips have no Recorded hearing that replays: `why`, on each side, each
    such clip has none."""

    why: str


@overload
def both_sides(
    test_clip_set: TestClipSet,
    test_clips: Sequence[TestClip],
    here: Side,
    mains_code: MainsCode,
    mains_newest_result: Callable[[], Played | NoMainsResult],
    *,
    play_main: bool,
    turn: TurnToPlay,
    may_rent: MayRent,
    card_kind: str | None,
) -> BothSides | Stopped: ...


@overload
def both_sides(
    test_clip_set: TestClipSet,
    test_clips: Sequence[TestClip],
    here: Side,
    mains_code: MainsCode,
    mains_newest_result: Callable[[], Played | NoMainsResult],
    *,
    play_main: bool,
    turn: TurnToPlay,
    may_rent: MayNotRent,
    card_kind: str | None,
) -> BothSides | NotRemade | Stopped: ...


def both_sides(
    test_clip_set: TestClipSet,
    test_clips: Sequence[TestClip],
    here: Side,
    mains_code: MainsCode,
    mains_newest_result: Callable[[], Played | NoMainsResult],
    *,
    play_main: bool,
    turn: TurnToPlay,
    may_rent: MayRent | MayNotRent,
    card_kind: str | None,
) -> BothSides | NotRemade | Stopped:
    """Every one of `test_clips`, of `test_clip_set`, played on this run's own side, `here`, and on main's beside it
    unless `here` is main's, from hearings on the kind of Card named `card_kind` when it names one, in `turn`, as
    `scores` plays them, each side with what it played with and the ways of hearing it played from.

    Main's side, beside a branch's, is main's latest commit, as `mains_code` hands it out, when `play_main` or when
    `card_kind` names a kind of Card; otherwise main's newest result, as `mains_newest_result` finds it, Reused with the
    title of each commit main has gained since, as `mains_code` finds them, with nothing played or remade for it; or,
    when there is none usable, main's latest commit, and why. Main's newest result is looked for only when main isn't
    to play anyway, and main's latest commit is checked out only when it plays, and given up once played. On main,
    `here` plays alone, kept as main's newest result only when its checkout holds main's latest commit, as
    `mains_code` finds it. A side left with a clip unheard isn't kept, so the next run plays it.

    Clips whose Recorded hearings Replaying finds stale, before anything plays, or that are refused once played, are
    remade in one rental as `may_rent` says, each by its own side's code, and Replaying is asked again (ADR 141). A clip
    the remake didn't bring home, having stopped at its quote, is left unheard, saying so, for the next run to remake,
    as is a clip first found refused once the clips found stale were remade. When `may_rent` is MAY_NOT_RENT:
    NotRemade, saying why each such clip has no hearing that replays, with nothing remade. Stopped, saying why, when a
    side can't be played, when the remake stops, or when a hearing it brought home still won't replay, saying where
    the GPUs' logs are."""
    if here.name == MAIN:
        alone = Playing(None, here, test_clip_set, card_kind, turn, holds_mains_latest=mains_code.holds_mains_latest())
        return _played_with_main_shown(alone, test_clips, may_rent, mains_played_because=None)
    # A run naming a kind of Card plays main on that kind, so never reuses main's newest result.
    main, mains_played_because = _mains_beside_the_branch(
        mains_code, mains_newest_result, play_main=play_main or card_kind is not None
    )
    with main as mains:
        beside = Playing(mains, here, test_clip_set, card_kind, turn, holds_mains_latest=True)
        return _played_with_main_shown(beside, test_clips, may_rent, mains_played_because)


def _mains_beside_the_branch(
    mains_code: MainsCode, mains_newest_result: Callable[[], Played | NoMainsResult], *, play_main: bool
) -> tuple[AbstractContextManager[Side | Reused], NoMainsResult | None]:
    """Main's side beside a branch's, and why main's latest commit plays when it is for want of a usable main's newest
    result, as `both_sides` promises."""
    if play_main:
        return mains_code.mains_latest(), None
    match mains_newest_result():
        case NoMainsResult() as why:
            return mains_code.mains_latest(), why
        case newest:
            reused = Reused(newest, since=None)
            since = mains_code.mains_commits_since(reused.commit)
            return contextlib.nullcontext(dataclasses.replace(reused, since=since)), None


def _played_with_main_shown(
    playing: Playing,
    test_clips: Sequence[TestClip],
    may_rent: MayRent | MayNotRent,
    mains_played_because: NoMainsResult | None,
) -> BothSides | NotRemade | Stopped:
    """Every one of `test_clips` played on every one of `playing`'s sides played now, and main's shown from main's
    newest result when `playing` reuses it; main played for want of one, as `mains_played_because` says, when it
    says."""
    every_name = [clip.name for clip in test_clips]
    played = _played_now(playing, test_clips, every_name, may_rent)
    if not isinstance(played, BothSides):
        return played
    if not isinstance(reused := playing.main, Reused):
        return dataclasses.replace(played, mains_played_because=mains_played_because)
    mains = SideScores(
        {name: reused.played.clips[name] for name in every_name}, reused.played.played_with, reused, 0, frozenset()
    )
    return BothSides({MAIN: mains, **played.sides}, played.remake, mains_played_because)


def _played_now(
    playing: Playing, test_clips: Sequence[TestClip], every_name: Sequence[str], may_rent: MayRent | MayNotRent
) -> BothSides | NotRemade | Stopped:
    """Every one of `test_clips`, named `every_name`, played on every one of `playing`'s sides played now, as
    `both_sides` promises."""
    sides = playing.sides
    asked = scores(playing, {side.name: every_name for side in sides})
    if isinstance(asked, Stopped):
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
            return BothSides(
                {
                    name: SideScores(first[name], side.played_with, asked.kept[name], 0, side.heard_from)
                    for name, side in asked.sides.items()
                },
                None,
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
) -> BothSides | Stopped:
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
    return BothSides(
        {
            side: SideScores(
                played[side],
                side_played.played_with,
                NotKept() if _unheard(played[side]) else played_again.kept[side],
                len(stale[side]) - len(still[side]),
                heard_first[side] | side_played.heard_from,
            )
            for side, side_played in played_again.sides.items()
        },
        remade,
        None,
    )


def _unheard(outcomes: Mapping[str, ClipResult | Unheard | Unscored]) -> dict[str, Unheard]:
    """Each of `outcomes` that is Unheard, by its clip's name."""
    return {name: outcome for name, outcome in outcomes.items() if isinstance(outcome, Unheard)}


def _whys(unheard: Mapping[str, Mapping[str, Unheard]]) -> str:
    """Why each `unheard` Test clip, by its side's name and then its own, has no Recorded hearing that replays."""
    return "; ".join(f"on {side}, {clip.why}" for side, clips in unheard.items() for clip in clips.values())


def _played_where_kept(playing: Playing, names: Collection[str]) -> Scores:
    """How each of `playing`'s sides played now played the Test clips named in `names`; each clip whose Recorded
    hearing is still stale on a side, as after a remake that stopped at its quote, Unheard there, saying why, and the
    rest played."""
    asked = scores(playing, {side.name: names for side in playing.sides})
    stale = asked.sides if isinstance(asked, Stale) else {}
    if stale:
        heard = {side: [name for name in names if name not in stale[side]] for side in stale}
        asked = scores(playing, heard)
    # Nothing is stale now, and the set opened a moment ago.
    assert isinstance(asked, Scores), asked
    return Scores(
        {
            name: Played(side.played_with, side.clips | stale.get(name, {}), side.heard_from)
            for name, side in asked.sides.items()
        },
        asked.kept,
    )
