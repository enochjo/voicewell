"""Findings: everything a full Bench run or a Quick look found, worked out in one place from how its sides played,
for the Report to keep in the results file and the summary to word, neither knowing how it was worked out. For a full
run, each side's Scenarios' scores; each Scenario compared with main's, clip by clip over the pairs both sides scored
(spec #58, stories 80 to 82), and which moves on the headline and speed are better, worse or within what the Test
clips can tell apart, by a bootstrap over whole Test clips; what wasn't scored and why, Bench bugs apart; the
measures main's code doesn't have yet (ADR 142); and each clip the two sides played from different Cards'
hearings. For a Quick look, each Scenario's first clip on both sides and whether it got better.

Its asks are `full_run_found` and `quick_look_found`; what they answer, `FullRunFound` and `QuickLookFound`, holds
every figure the Report and the summary lay out, so a new Measure in Replaying's `MEASURES` reaches both through
here with no edit to either."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from voicewell.bench.replaying import (
    BothSides,
    Remade,
    SideScores,
    HEADLINE,
    MAIN,
    MARKED,
    MEASURES,
    ClipResult,
    Kept,
    Measure,
    NoMainsResult,
    Recipe,
    ScenarioResult,
    TestClip,
    Unheard,
    Unscored,
    not_measured,
)

# The confidence range a real move's must exclude no change from (ADR 142), and how many times whole clips are
# resampled for it: an unmeasured starting value (ADR 101).
_CONFIDENCE = 0.95
_RESAMPLES = 10_000


@dataclass(frozen=True)
class Move:
    """One measure of one Scenario on both sides, over the Test clips both sides scored it on: main's mean
    and the branch's, and the mean per-clip difference, branch minus main."""

    main: float
    branch: float
    difference: float


@dataclass(frozen=True)
class MarkedMove(Move):
    """A move on the headline or speed, with the 95% confidence range of its difference and whether that range
    excludes no change, so the move is real (ADR 142)."""

    range: tuple[float, float]
    real: bool


@dataclass(frozen=True)
class NotOnMain:
    """A measure main's code doesn't have yet, so nothing is compared (ADR 142): the branch's mean over the Test clips
    both sides scored, None when none had it."""

    branch: float | None


@dataclass(frozen=True)
class ScenarioComparison:
    """One Scenario's comparison: how many Test clips both sides scored, each measure's move by the measure, and
    each clip's difference in each measure, by the clip's name."""

    scenario: str
    test_clips: int
    moves: dict[Measure, Move | NotOnMain | None]
    differences: dict[str, dict[Measure, float | None]]


@dataclass(frozen=True)
class ScoredSide:
    """One side of a full run: its `name`; what it `played_with`; how it `played` each Test clip, by name; how many of
    them the run's remake brought home for it, `clips_remade`; its `scenarios`' scores, of the clips it scored, each
    the mean of its scored clips', with no score averaged across Scenarios; and how it is `kept`."""

    name: str
    played_with: Mapping[str, object]
    played: Mapping[str, ClipResult | Unheard | Unscored]
    clips_remade: int
    scenarios: Sequence[ScenarioResult]
    kept: Kept


@dataclass(frozen=True)
class NotScored:
    """A Test clip of a Scenario a `side` didn't score, and why: for want of a Recorded hearing that replays, or, a
    `bench_bug`, because its Transcript couldn't be scored, which correct scoring never meets (ADR 142)."""

    name: str
    scenario: str
    side: str
    why: str
    bench_bug: bool


@dataclass(frozen=True)
class MarkedOne:
    """One Scenario's `move` on a marked `measure`, the headline or speed (ADR 142)."""

    scenario: str
    measure: Measure
    move: MarkedMove


@dataclass(frozen=True)
class UnjudgedOne:
    """One Scenario's `move` on a marked `measure` main's code doesn't have yet, so no Real move can be judged on it
    (ADR 142)."""

    scenario: str
    measure: Measure
    move: NotOnMain


@dataclass(frozen=True)
class AgainstMain:
    """Main's side, played or reused beside the branch's in a full run, and each Scenario's `comparison` with it, clip by
    clip; and why main was played, `played_because`, when it was for want of a main's newest result
    to reuse, None otherwise."""

    side: ScoredSide
    comparison: Sequence[ScenarioComparison]
    played_because: NoMainsResult | None

    @property
    def not_on_main(self) -> list[Measure]:
        """Each measure main's code doesn't have yet, as its scored clips say (ADR 142)."""
        return not_measured(self.side.played.values())

    @property
    def unjudged(self) -> list[Measure]:
        """Each marked measure no Real move can be judged on, as main's code doesn't have it yet (ADR 142)."""
        return [measure for measure in MARKED if measure in self.not_on_main]

    @property
    def unjudged_moves(self) -> list[UnjudgedOne]:
        """Each Scenario's branch figure on each unjudged measure, where the branch has one."""
        return [
            UnjudgedOne(compared.scenario, measure, move)
            for compared in self.comparison
            for measure in self.unjudged
            if isinstance(move := compared.moves[measure], NotOnMain) and move.branch is not None
        ]

    @property
    def better(self) -> list[MarkedOne]:
        """Each Real move down, better on the branch (ADR 142)."""
        return [one for one in self._marked() if one.move.real and one.move.difference < 0]

    @property
    def worse(self) -> list[MarkedOne]:
        """Each Real move up, worse on the branch (ADR 142)."""
        return [one for one in self._marked() if one.move.real and one.move.difference >= 0]

    @property
    def within(self) -> list[MarkedOne]:
        """Each marked move within what the Test clips can tell apart (ADR 142)."""
        return [one for one in self._marked() if not one.move.real]

    @property
    def uncompared(self) -> list[str]:
        """Each Scenario with no Test clip scored on both sides."""
        return [compared.scenario for compared in self.comparison if not compared.test_clips]

    def _marked(self) -> list[MarkedOne]:
        """Each Scenario's move on each marked measure main has, in the comparison's order."""
        return [
            MarkedOne(compared.scenario, measure, move)
            for compared in self.comparison
            for measure in MARKED
            if isinstance(move := compared.moves[measure], MarkedMove)
        ]


@dataclass(frozen=True)
class OnOtherCards:
    """A Test clip, `name`, the two sides played from hearings made on different kinds of Card, `mains` and
    `branchs`, so its move holds the two Cards' noise."""

    name: str
    mains: str
    branchs: str


@dataclass(frozen=True)
class FullRunFound:
    """What a full run found: how many Test clips the set holds, `in_set`; its `remake`, None when none was needed;
    the `branch`'s side, and `main`'s beside it, None when main didn't play; each clip `not_scored`, on either side,
    and why; and each clip played `on_other_cards`."""

    in_set: int
    remake: Remade | None
    branch: ScoredSide
    main: AgainstMain | None
    not_scored: Sequence[NotScored]
    on_other_cards: Sequence[OnOtherCards]


def full_run_found(
    scenarios: Sequence[Recipe],
    test_clips: Sequence[TestClip],
    played: BothSides,
    branch: str,
) -> FullRunFound:
    """What the full run that played `test_clips`, every one in its set, of `scenarios` found, on `branch`'s side, and
    on main's beside it, played or reused, unless the run is on main, as `played` holds them, with why main was played
    when it was for want of a main's newest result. A clip unheard is not scored, with why, and a
    clip unscored is a Bench bug (ADR 142)."""
    branchs, not_scored = _scored(branch, played.sides[branch], scenarios, test_clips)
    against: AgainstMain | None = None
    on_other_cards: list[OnOtherCards] = []
    if branch != MAIN:
        mains, mains_not_scored = _scored(MAIN, played.sides[MAIN], scenarios, test_clips)
        not_scored += mains_not_scored
        against = AgainstMain(
            mains,
            [
                _compare(mine.scenario, theirs.test_clips, mine.test_clips)
                for mine, theirs in zip(branchs.scenarios, mains.scenarios, strict=True)
            ],
            played.mains_played_because,
        )
        on_other_cards = [
            OnOtherCards(name, mine.card, theirs.card)
            for name, mine in mains.played.items()
            if isinstance(mine, ClipResult)
            and isinstance(theirs := branchs.played[name], ClipResult)
            and mine.card != theirs.card
        ]
    return FullRunFound(len(test_clips), played.remake, branchs, against, not_scored, on_other_cards)


def _scored(
    name: str, side: SideScores, scenarios: Sequence[Recipe], clips: Sequence[TestClip]
) -> tuple[ScoredSide, list[NotScored]]:
    """The side named `name`, as `side` played it, with each Scenario's results from how its clips
    played, and the clips it didn't score and why."""
    results = []
    unscored = []
    for recipe in scenarios:
        scored = []
        for clip in clips:
            if clip.scenario != recipe.scenario:
                continue
            match side.played[clip.name]:
                case Unheard(why):
                    unscored.append(NotScored(clip.name, clip.scenario, name, why, bench_bug=False))
                case Unscored(why):
                    unscored.append(NotScored(clip.name, clip.scenario, name, why, bench_bug=True))
                case ClipResult() as result:
                    scored.append(result)
        results.append(ScenarioResult.of(recipe.scenario, scored))
    return ScoredSide(name, side.played_with, side.played, side.clips_remade, results, side.kept), unscored


def _compare(scenario: str, mains: Sequence[ClipResult], branches: Sequence[ClipResult]) -> ScenarioComparison:
    """Scenario `scenario`'s comparison of the branch's scored Test clips, `branches`, with main's, `mains`, clip by
    clip over the clips both scored, in every one of `MEASURES`. A move on a measure in `MARKED`, the headline or speed,
    is real when the 95% confidence range of its mean per-clip difference, from resampling whole clips, excludes zero
    (ADR 142). A measure main's code doesn't have yet, as any of `mains` says, is NotOnMain."""
    by_name = {clip.name: clip for clip in mains}
    pairs = [(by_name[clip.name], clip) for clip in branches if clip.name in by_name]
    not_on_main = not_measured(mains)
    moves = {
        measure: NotOnMain(_mean([branch for _, branch in pairs], measure))
        if measure in not_on_main
        else _move(pairs, measure)
        for measure in MEASURES
    }
    differences = {
        branch.name: {measure: _difference(main, branch, measure) for measure in MEASURES} for main, branch in pairs
    }
    return ScenarioComparison(scenario, len(pairs), moves, differences)


def _mean(clips: Sequence[ClipResult], measure: Measure) -> float | None:
    values = [value for clip in clips if (value := clip[measure]) is not None]
    return float(np.mean(values)) if values else None


def _move(pairs: Sequence[tuple[ClipResult, ClipResult]], measure: Measure) -> Move | None:
    both = [
        (main_value, branch_value)
        for main, branch in pairs
        if (main_value := main[measure]) is not None and (branch_value := branch[measure]) is not None
    ]
    if not both:
        return None
    main_values, branch_values = np.array(both).T
    differences = branch_values - main_values
    means = float(np.mean(main_values)), float(np.mean(branch_values)), float(np.mean(differences))
    if measure not in MARKED:
        return Move(*means)
    # Whole clips resampled with replacement, the same draws every run, so a run's marks are repeatable.
    draws = np.random.default_rng(0).integers(0, len(differences), (_RESAMPLES, len(differences)))
    low, high = np.percentile(differences[draws].mean(axis=1), [50 * (1 - _CONFIDENCE), 50 * (1 + _CONFIDENCE)])
    return MarkedMove(*means, (float(low), float(high)), bool(low > 0 or high < 0))


def _difference(main: ClipResult, branch: ClipResult, measure: Measure) -> float | None:
    main_value, branch_value = main[measure], branch[measure]
    return None if main_value is None or branch_value is None else branch_value - main_value


@dataclass(frozen=True)
class LookedAtClip:
    """The one Test clip of a Scenario a Quick look played: its `scenario` and `name`, and how it played on `main` and
    on the `branch`."""

    scenario: str
    name: str
    main: ClipResult | Unheard | Unscored
    branch: ClipResult | Unheard | Unscored

    @property
    def better(self) -> bool:
        """Whether it got better on the branch: its headline down, scored on both."""
        return (
            isinstance(self.branch, ClipResult)
            and isinstance(self.main, ClipResult)
            and (my_headline := self.branch[HEADLINE]) is not None
            and (their_headline := self.main[HEADLINE]) is not None
            and my_headline < their_headline
        )


@dataclass(frozen=True)
class QuickLookFound:
    """What a Quick look found: what the branch's side `played_with`, and main's, `mains_played_with`; each Scenario's
    first Test clip it looked at, `clips`, on both sides; how main's side is kept, `mains_kept`, Reused when it was
    main's newest result; and why main was played, `mains_played_because`, when it was for want of a main's newest
    result to reuse, None otherwise."""

    played_with: Mapping[str, object]
    mains_played_with: Mapping[str, object]
    clips: Sequence[LookedAtClip]
    mains_kept: Kept
    mains_played_because: NoMainsResult | None

    @property
    def not_on_main(self) -> list[Measure]:
        """Each measure main's code doesn't have yet, as its scored clips say (ADR 142)."""
        return not_measured(clip.main for clip in self.clips)

    @property
    def better(self) -> int:
        """How many of its clips got better on the branch."""
        return sum(clip.better for clip in self.clips)


def quick_look_found(firsts: Sequence[TestClip], played: BothSides, branch: str) -> QuickLookFound:
    """What the Quick look that played `firsts` on `branch`'s side beside main's found, as `played` holds them, with
    why main was played when it was for want of a main's newest result."""
    mains, branchs = played.sides[MAIN], played.sides[branch]
    return QuickLookFound(
        branchs.played_with,
        mains.played_with,
        [LookedAtClip(clip.scenario, clip.name, mains.played[clip.name], branchs.played[clip.name]) for clip in firsts],
        mains.kept,
        played.mains_played_because,
    )
