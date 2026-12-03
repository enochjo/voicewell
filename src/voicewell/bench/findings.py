"""Findings: everything a Bench run found, a full run or a Quick look alike, worked out in one place from how its sides
played, for the Report to keep in the results file and the summary to word, neither knowing how it was worked out:
each side's Scenarios' scores; each Scenario compared with main's, clip by clip over the pairs both sides scored
(spec #58, stories 80 to 82), and which moves on the headline and Final are better, worse or within what the Test
clips can tell apart, by a bootstrap over whole Test clips, a Quick look's never real; what wasn't scored and why,
Bench bugs apart; the measures main's code doesn't have yet (ADR 142); and each clip the two sides played from
different Cards' hearings.

Its main ask is `found`; its other, `scored`, scores one side alone, as tuning does. What `found` answers, `Found`,
holds every figure the Report and the summary lay out, so a new Measure in Replaying's `MEASURES` reaches both through
here with no edit to either."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from voicewell.bench.replaying import (
    HEADLINE,
    MAIN,
    MARKED,
    MEASURES,
    BothSides,
    ClipResult,
    Kept,
    Measure,
    Remade,
    ScenarioResult,
    SideScores,
    TestClip,
    Unheard,
    Unplayable,
    Unscored,
    not_measured,
)
from voicewell.bench.run_record import Clips, NoMainsResult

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
    """A move on the headline or Final, with the 95% confidence range of its difference and whether that range
    excludes no change on a full run, so the move is real (ADR 142); a Quick look's never is."""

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
    """One Scenario's `move` on a marked `measure`, the headline or Final (ADRs 142 and 143)."""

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
    """Main's side, played, reused or unplayable beside the branch's, and each Scenario's `comparison` with it, clip by
    clip; and why main was played, `played_because`, when it was for want of a main's newest result to reuse, None
    otherwise."""

    side: ScoredSide
    comparison: Sequence[ScenarioComparison]
    played_because: NoMainsResult | None

    @property
    def unplayable(self) -> Unplayable | None:
        """Main's side when main's code couldn't play the set, so the branch is shown alone; None when it played or
        was reused."""
        return self.side.kept if isinstance(self.side.kept, Unplayable) else None

    @property
    def not_on_main(self) -> list[Measure]:
        """Each measure main's code doesn't have yet, as its scored clips say (ADR 142); every one when main's code
        couldn't play the set."""
        return list(MEASURES) if self.unplayable else not_measured(self.side.played.values())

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
    def on_the_headline(self) -> list[MarkedOne]:
        """Each Scenario's move on the headline, real or not, where main has it."""
        return [one for one in self._marked() if one.measure is HEADLINE]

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
        """Each Scenario with no Test clip scored on both sides, when main played or was reused."""
        if self.unplayable:
            return []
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
class Found:
    """What a Bench run found: which Test clips it chose, `clips`, and how many it played, `played`; its `remake`, None
    when none was needed; the `branch`'s side, and `main`'s beside it; each clip `not_scored`, on either side, and why;
    and each clip played `on_other_cards`."""

    clips: Clips
    played: int
    remake: Remade | None
    branch: ScoredSide
    main: AgainstMain
    not_scored: Sequence[NotScored]
    on_other_cards: Sequence[OnOtherCards]


def found(
    clips: Clips,
    by_scenario: Mapping[str, Sequence[TestClip]],
    played: BothSides,
    branch: str,
    played_because: NoMainsResult | None,
) -> Found:
    """What the run that chose `clips` and played them, `by_scenario`, by its Scenario's name, found on `branch`'s
    side, and on main's beside it, played or reused, as `played` holds them; with why main was played,
    `played_because`, when it was for want of a main's newest result. A clip unheard is not scored, with why, and a
    clip unscored is a Bench bug (ADR 142). When main's code couldn't play the set, every measure is shown on the
    branch alone, as one main's code doesn't have yet, over every clip the branch scored. A Quick look's moves are never real, as so few clips can't tell a real move
    from luck (ADR 142)."""
    branchs, not_scored = scored(branch, played.sides[branch], by_scenario)
    mains, mains_not_scored = scored(MAIN, played.sides[MAIN], by_scenario)
    alone = isinstance(mains.kept, Unplayable)
    against = AgainstMain(
        mains,
        [
            _compare(mine.scenario, theirs.test_clips, mine.test_clips, judged=clips is Clips.EVERY_CLIP, alone=alone)
            for mine, theirs in zip(branchs.scenarios, mains.scenarios, strict=True)
        ],
        played_because,
    )
    on_other_cards = [
        OnOtherCards(name, mine.card, theirs.card)
        for name, mine in mains.played.items()
        if isinstance(mine, ClipResult)
        and isinstance(theirs := branchs.played[name], ClipResult)
        and mine.card != theirs.card
    ]
    return Found(
        clips,
        sum(map(len, by_scenario.values())),
        played.remake,
        branchs,
        against,
        [*not_scored, *mains_not_scored],
        on_other_cards,
    )


def scored(
    name: str, side: SideScores, by_scenario: Mapping[str, Sequence[TestClip]]
) -> tuple[ScoredSide, list[NotScored]]:
    """The side named `name`, as `side` played it, with each Scenario's results from how its clips
    played, and the clips it didn't score and why."""
    results = []
    unscored = []
    for scenario, clips in by_scenario.items():
        scored = []
        # Main's side has no clip when its code couldn't play the set.
        for clip in (clip for clip in clips if clip.name in side.played):
            match side.played[clip.name]:
                case Unheard(why):
                    unscored.append(NotScored(clip.name, clip.scenario, name, why, bench_bug=False))
                case Unscored(why):
                    unscored.append(NotScored(clip.name, clip.scenario, name, why, bench_bug=True))
                case ClipResult() as result:
                    scored.append(result)
        results.append(ScenarioResult.of(scenario, scored))
    return ScoredSide(name, side.played_with, side.played, side.clips_remade, results, side.kept), unscored


def _compare(
    scenario: str, mains: Sequence[ClipResult], branches: Sequence[ClipResult], *, judged: bool, alone: bool
) -> ScenarioComparison:
    """Scenario `scenario`'s comparison of the branch's scored Test clips, `branches`, with main's, `mains`, clip by
    clip over the clips both scored, in every one of `MEASURES`. A move on a measure in `MARKED`, the headline or Final,
    is real when it is `judged` and the 95% confidence range of its mean per-clip difference, from resampling whole
    clips, excludes zero (ADR 142). A measure main's code doesn't have yet, as any of `mains` says, is NotOnMain; every
    one is, over all of `branches`, when the branch is shown `alone`, as main's code couldn't play the set."""
    if alone:
        return ScenarioComparison(
            scenario, 0, {measure: NotOnMain(_mean(branches, measure)) for measure in MEASURES}, {}
        )
    by_name = {clip.name: clip for clip in mains}
    pairs = [(by_name[clip.name], clip) for clip in branches if clip.name in by_name]
    not_on_main = not_measured(mains)
    moves = {
        measure: NotOnMain(_mean([branch for _, branch in pairs], measure))
        if measure in not_on_main
        else _move(pairs, measure, judged=judged)
        for measure in MEASURES
    }
    differences = {
        branch.name: {measure: _difference(main, branch, measure) for measure in MEASURES} for main, branch in pairs
    }
    return ScenarioComparison(scenario, len(pairs), moves, differences)


def _mean(clips: Sequence[ClipResult], measure: Measure) -> float | None:
    values = [value for clip in clips if (value := clip[measure]) is not None]
    return float(np.mean(values)) if values else None


def _move(pairs: Sequence[tuple[ClipResult, ClipResult]], measure: Measure, *, judged: bool) -> Move | None:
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
    return MarkedMove(*means, (float(low), float(high)), judged and bool(low > 0 or high < 0))


def _difference(main: ClipResult, branch: ClipResult, measure: Measure) -> float | None:
    main_value, branch_value = main[measure], branch[measure]
    return None if main_value is None or branch_value is None else branch_value - main_value
