"""Both sides' scores (ADR 141): the branch's side and main's beside it, played on the Test clips from Recorded hearings
that replay, those that came back unheard remade in one Bench rental and played again, when renting is allowed; main's
played from its own copy of the code, or reused from main's newest result, as the run decided it."""

import contextlib
import dataclasses
from collections.abc import Collection, Mapping, Sequence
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
    NotKept,
    Playing,
    Reused,
    Scores,
    Side,
    Unplayable,
    scores,
)
from voicewell.bench.replaying.test_clip_set import TestClip, TestClipSet
from voicewell.bench.replaying.turns import TurnToPlay
from voicewell.bench.run_record import Stopped


@dataclass(frozen=True)
class MayRent:
    """Renting is allowed: unheard Test clips' Recorded hearings are remade in one rental through `remaking`, what
    each GPU left kept in the folder `logs`."""

    remaking: Remaking
    logs: Path


@dataclass(frozen=True)
class MayNotRent:
    """Renting isn't allowed, as on a Quick look (ADR 142): nothing is remade."""


MAY_NOT_RENT: Final = MayNotRent()


@dataclass(frozen=True)
class SideScores:
    """One side's Test clips played, and those first unheard played again once remade: how it `played` each clip, by the
    clip's name; what it `played_with`; how it is `kept`; how many of its clips the remake brought home,
    `clips_remade`; and each way of hearing its clips were played from, `heard_from`, none when nothing was played."""

    played: dict[str, ClipResult | Unheard | Unscored]
    played_with: dict[str, object]
    kept: Kept
    clips_remade: int
    heard_from: frozenset[WayOfHearing]


@dataclass(frozen=True)
class BothSides:
    """The Test clips played on this run's side and on main's beside it, those first unheard played again once remade:
    each side's, by its name, main's under MAIN; and the `remake`, None when no remake was needed."""

    sides: dict[str, SideScores]
    remake: Remade | None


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
    main: MainsCode | Reused,
    *,
    turn: TurnToPlay,
    may_rent: MayRent,
    card_kind: str | None,
) -> BothSides | Stopped: ...


@overload
def both_sides(
    test_clip_set: TestClipSet,
    test_clips: Sequence[TestClip],
    here: Side,
    main: MainsCode | Reused,
    *,
    turn: TurnToPlay,
    may_rent: MayNotRent,
    card_kind: str | None,
) -> BothSides | NotRemade | Stopped: ...


def both_sides(
    test_clip_set: TestClipSet,
    test_clips: Sequence[TestClip],
    here: Side,
    main: MainsCode | Reused,
    *,
    turn: TurnToPlay,
    may_rent: MayRent | MayNotRent,
    card_kind: str | None,
) -> BothSides | NotRemade | Stopped:
    """Every one of `test_clips`, of `test_clip_set`, played on this run's own side, `here`, a branch's, and on main's
    beside it, from hearings on the kind of Card named `card_kind` when it names one, in `turn`, as `scores` plays
    them, each side with what it played with and the ways of hearing it played from.

    Main's side, beside a branch's, is main's newest result when `main` is one, Reused, with nothing played or remade
    for it; otherwise main's latest commit, as `main` hands it out, checked out only to play and given up once played.
    When main's code can't play the set, its side is Unplayable, with no clip played, remade or kept for it, and the
    branch is played alone. A side left with a clip unheard isn't kept, so the next run plays it.

    Every clip is played first. Those that come back unheard on a side, having no Recorded hearing that replays, are
    remade in one rental as `may_rent` says, each by its own side's code, and only those are played again on every side
    (ADR 141). A clip the remake didn't bring home, having stopped at its quote, is left unheard, saying so, for the
    next run to remake. When `may_rent` is MAY_NOT_RENT: NotRemade, saying why each such clip has no hearing that
    replays, with nothing remade. Stopped, saying why, when a side can't be played, when the remake stops, or when a
    hearing it brought home still won't replay, saying where the GPUs' logs are."""
    beside: AbstractContextManager[Side | Reused] = (
        contextlib.nullcontext(main) if isinstance(main, Reused) else main.mains_latest()
    )
    with beside as mains:
        playing = Playing(mains, here, test_clip_set, card_kind, turn)
        return _played_with_main_shown(playing, test_clips, may_rent)


@overload
def side_alone(
    test_clip_set: TestClipSet, test_clips: Sequence[TestClip], here: Side, *, turn: TurnToPlay, may_rent: MayRent
) -> BothSides | Stopped: ...


@overload
def side_alone(
    test_clip_set: TestClipSet, test_clips: Sequence[TestClip], here: Side, *, turn: TurnToPlay, may_rent: MayNotRent
) -> BothSides | NotRemade | Stopped: ...


def side_alone(
    test_clip_set: TestClipSet,
    test_clips: Sequence[TestClip],
    here: Side,
    *,
    turn: TurnToPlay,
    may_rent: MayRent | MayNotRent,
) -> BothSides | NotRemade | Stopped:
    """Every one of `test_clips`, of `test_clip_set`, played on `here` alone, never beside main, in `turn`, as `scores`
    plays a side; those that come back unheard remade in one rental as `may_rent` says and played again, as
    `both_sides` does, or, when `may_rent` is MAY_NOT_RENT, NotRemade, saying why each has no hearing that replays,
    with nothing remade. Its one side is under `here`'s name, and it is never kept as main's. Stopped, saying why, when
    the side can't be played, when the remake stops, or when a hearing it brought home still won't replay."""
    assert here.name != MAIN, "main's side is only ever played beside a branch's"
    playing = Playing(Unplayable("played alone"), here, test_clip_set, None, turn)
    asked = scores(playing, {here.name: [clip.name for clip in test_clips]})
    if isinstance(asked, Stopped):
        return asked
    return _played_after(playing, asked, test_clips, may_rent)


def _played_with_main_shown(
    playing: Playing, test_clips: Sequence[TestClip], may_rent: MayRent | MayNotRent
) -> BothSides | NotRemade | Stopped:
    """Every one of `test_clips` played on every one of `playing`'s sides played now, and main's shown from main's
    newest result when `playing` reuses it."""
    every_name = [clip.name for clip in test_clips]
    played = _played_now(playing, test_clips, every_name, may_rent)
    if not isinstance(played, BothSides) or not isinstance(reused := playing.main, Reused):
        return played
    mains = SideScores(
        {name: reused.played.clips[name] for name in every_name}, reused.played.played_with, reused, 0, frozenset()
    )
    return BothSides({MAIN: mains, **played.sides}, played.remake)


def _played_now(
    playing: Playing, test_clips: Sequence[TestClip], every_name: Sequence[str], may_rent: MayRent | MayNotRent
) -> BothSides | NotRemade | Stopped:
    """Every one of `test_clips`, named `every_name`, played on every one of `playing`'s sides played now, as
    `both_sides` promises."""
    asked = scores(playing, {side.name: every_name for side in playing.sides})
    if isinstance(asked, Stopped):
        return asked
    if asked.unplayable is not None:
        playing = dataclasses.replace(playing, main=asked.unplayable)
        return _with_main_unplayable(_played_after(playing, asked, test_clips, may_rent), asked.unplayable)
    return _played_after(playing, asked, test_clips, may_rent)


def _with_main_unplayable(
    played: BothSides | NotRemade | Stopped, unplayable: Unplayable
) -> BothSides | NotRemade | Stopped:
    """`played`, the branch's side alone, with main's side beside it shown `unplayable`: no clip played or kept."""
    if not isinstance(played, BothSides):
        return played
    return BothSides({MAIN: SideScores({}, {}, unplayable, 0, frozenset()), **played.sides}, played.remake)


def _played_after(
    playing: Playing, asked: Scores, test_clips: Sequence[TestClip], may_rent: MayRent | MayNotRent
) -> BothSides | NotRemade | Stopped:
    """Every one of `test_clips` on every one of `playing`'s sides played now, once each first played as `asked` says,
    as `both_sides` promises."""
    sides = playing.sides
    first = {name: dict(side.clips) for name, side in asked.sides.items()}
    unheard = {name: _unheard(outcomes) for name, outcomes in first.items()}
    if not any(unheard.values()):
        return BothSides(
            {
                name: SideScores(first[name], side.played_with, asked.kept[name], 0, side.heard_from)
                for name, side in asked.sides.items()
            },
            None,
        )
    if isinstance(may_rent, MayNotRent):
        return NotRemade(_whys(unheard))
    by_name = {clip.name: clip for clip in test_clips}
    orders = [Order(side.name, side.code(), [by_name[name] for name in unheard[side.name]]) for side in sides]
    remade = may_rent.remaking.remake(playing.test_clip_set, orders, playing.card_kind, may_rent.logs)
    if isinstance(remade, Stopped):
        return Stopped(f"{_whys(unheard)}. Remaking them stopped: {remade.reason}")
    brought_home = {side.name: names for side, names in zip(sides, remade.brought_home, strict=True)}
    return _after_the_remake(playing, asked, unheard, brought_home, remade)


def _after_the_remake(
    playing: Playing,
    first: Scores,
    unheard: Mapping[str, Mapping[str, Unheard]],
    brought_home: Mapping[str, Collection[str]],
    remade: Remade,
) -> BothSides | Stopped:
    """Each of `playing`'s sides once a remake of the Test clips it played `first` `unheard`, by its name, brought
    home those named in `brought_home`, as `remade` says, with every clip unheard on any side played again on every
    side over how it played first, so the branch's still follows main's Card. A clip the remake didn't bring home is
    left unheard, saying so, for the next run to remake. Stopped, saying why and where the GPUs' logs are, when a
    hearing it brought home still won't replay."""
    again = sorted({name for names in unheard.values() for name in names})
    played_again = scores(playing, {side.name: again for side in playing.sides})
    # The set opened a moment ago.
    assert isinstance(played_again, Scores), played_again
    played = {side: first.sides[side].clips | side_played.clips for side, side_played in played_again.sides.items()}
    still = {side: _unheard({name: played[side][name] for name in names}) for side, names in unheard.items()}
    wont_replay = {
        side: {name: refused for name, refused in still_unheard.items() if name in brought_home[side]}
        for side, still_unheard in still.items()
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
                len(unheard[side]) - len(still[side]),
                first.sides[side].heard_from | side_played.heard_from,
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
