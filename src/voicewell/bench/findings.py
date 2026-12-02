"""Findings: what a full Bench run or a Quick look found, worked out once from its fresh scores, for the Report to keep
and the summary to word. For a full run, each side's Scenarios' scores; each Scenario compared with main's, clip by
clip over the pairs both sides scored, and which moves are better, worse or within what the Test clips can tell apart
(ADR 66); what wasn't scored and why, Bench bugs apart (ADR 71); the measures main's code doesn't have yet (ADR 75);
each clip the two sides played from different Cards' hearings; and each side edited while it played (ADR 72). For a
Quick look, each Scenario's first clip on both sides and whether it got better."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from voicewell.bench.comparing import MarkedMove, NotOnMain, ScenarioComparison, compare
from voicewell.bench.fresh_scores import Fresh, FreshSide
from voicewell.bench.replaying import ClipResult, Edited, Kept, Recipe, TestClip, Unheard, Unscored
from voicewell.bench.replaying.measures import HEADLINE, MARKED, Measure, ScenarioResult, not_measured


@dataclass(frozen=True)
class ScoredSide:
    """One side of a full run: its `name`; how it `played` each Test clip, by name; how many of them the run's remake
    brought home for it, `clips_remade`; its `scenarios`' scores, of the clips it scored, each the mean of its scored
    clips', with no score averaged across Scenarios; and how it is `kept`."""

    name: str
    played: Mapping[str, ClipResult | Unheard | Unscored]
    clips_remade: int
    scenarios: Sequence[ScenarioResult]
    kept: Kept


@dataclass(frozen=True)
class NotScored:
    """A Test clip of a Scenario a `side` didn't score, and why: for want of a Recorded hearing that replays, or, a
    `bench_bug`, because its Transcript couldn't be scored, which correct scoring never meets (ADR 71)."""

    name: str
    scenario: str
    side: str
    why: str
    bench_bug: bool


@dataclass(frozen=True)
class MarkedOne:
    """One Scenario's `move` on a marked `measure`, the headline or speed (ADR 66)."""

    scenario: str
    measure: Measure
    move: MarkedMove


@dataclass(frozen=True)
class UnjudgedOne:
    """One Scenario's `move` on a marked `measure` main's code doesn't have yet, so no Real move can be judged on it
    (ADR 75)."""

    scenario: str
    measure: Measure
    move: NotOnMain


@dataclass(frozen=True)
class AgainstMain:
    """Main's side, played beside the branch's in a full run, and each Scenario's `comparison` with it, as `compare`
    compares them."""

    side: ScoredSide
    comparison: Sequence[ScenarioComparison]

    @property
    def not_on_main(self) -> list[Measure]:
        """Each measure main's code doesn't have yet, as its scored clips say (ADR 75)."""
        return not_measured(self.side.played.values())

    @property
    def unjudged(self) -> list[Measure]:
        """Each marked measure no Real move can be judged on, as main's code doesn't have it yet (ADR 75)."""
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
        """Each Real move down, better on the branch (ADR 66)."""
        return [one for one in self._marked() if one.move.real and one.move.difference < 0]

    @property
    def worse(self) -> list[MarkedOne]:
        """Each Real move up, worse on the branch (ADR 66)."""
        return [one for one in self._marked() if one.move.real and one.move.difference >= 0]

    @property
    def within(self) -> list[MarkedOne]:
        """Each marked move within what the Test clips can tell apart (ADR 66)."""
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
    """What a full run found: the `branch`'s side, and `main`'s beside it, None when main didn't play; each clip
    `not_scored`, on either side, and why; and each clip played `on_other_cards`."""

    branch: ScoredSide
    main: AgainstMain | None
    not_scored: Sequence[NotScored]
    on_other_cards: Sequence[OnOtherCards]

    @property
    def sides(self) -> list[ScoredSide]:
        """Every side played, main's first, as it plays first."""
        return [self.branch] if self.main is None else [self.main.side, self.branch]

    @property
    def edited(self) -> list[str]:
        """The name of each side whose code was edited while the run played, so its scores aren't kept (ADR 72),
        main's first."""
        return [side.name for side in self.sides if isinstance(side.kept, Edited)]


def full_run_found(
    scenarios: Sequence[Recipe], test_clips: Sequence[TestClip], fresh: Fresh, branch: str, main: str | None
) -> FullRunFound:
    """What the full run that played `test_clips` of `scenarios` found, on `branch`'s side, and on `main`'s beside it
    when main played, as `fresh` holds them. A clip unheard is not scored, with why, and a clip unscored is a Bench bug
    (ADR 71)."""
    branchs, not_scored = _scored(branch, fresh.sides[branch], scenarios, test_clips)
    against: AgainstMain | None = None
    on_other_cards: list[OnOtherCards] = []
    if main is not None:
        mains, mains_not_scored = _scored(main, fresh.sides[main], scenarios, test_clips)
        not_scored += mains_not_scored
        against = AgainstMain(
            mains,
            [
                compare(mine.scenario, theirs.test_clips, mine.test_clips)
                for mine, theirs in zip(branchs.scenarios, mains.scenarios, strict=True)
            ],
        )
        on_other_cards = [
            OnOtherCards(name, mine.card, theirs.card)
            for name, mine in mains.played.items()
            if isinstance(mine, ClipResult)
            and isinstance(theirs := branchs.played[name], ClipResult)
            and mine.card != theirs.card
        ]
    return FullRunFound(branchs, against, not_scored, on_other_cards)


def _scored(
    name: str, side: FreshSide, scenarios: Sequence[Recipe], clips: Sequence[TestClip]
) -> tuple[ScoredSide, list[NotScored]]:
    """The side named `name`, as its fresh scores `side` played it, with each Scenario's results from how its clips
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
    return ScoredSide(name, side.played, side.clips_remade, results, side.kept), unscored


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
    """What a Quick look found: each Scenario's first Test clip it looked at, `clips`, on both sides."""

    clips: Sequence[LookedAtClip]

    @property
    def not_on_main(self) -> list[Measure]:
        """Each measure main's code doesn't have yet, as its scored clips say (ADR 75)."""
        return not_measured(clip.main for clip in self.clips)

    @property
    def better(self) -> int:
        """How many of its clips got better on the branch."""
        return sum(clip.better for clip in self.clips)


def quick_look_found(firsts: Sequence[TestClip], fresh: Fresh, branch: str, main: str) -> QuickLookFound:
    """What the Quick look that played `firsts` on `branch`'s side and `main`'s found, as `fresh` holds them."""
    mains, branchs = fresh.sides[main], fresh.sides[branch]
    return QuickLookFound(
        [LookedAtClip(clip.scenario, clip.name, mains.played[clip.name], branchs.played[clip.name]) for clip in firsts]
    )
