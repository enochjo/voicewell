"""A branch compared with main, clip by clip (spec #58, stories 80 to 82): each Scenario's measures on both sides, with
the headline's and speed's moves marked real or not by a bootstrap over whole Test clips (ADR 66)."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from voicewell.bench.replaying import COST, MEASURES, ClipResult, not_measured

# Only these are marked, the headline and speed: marking every number would mark one in twenty by luck (ADR 66).
MARKED = ("tcpwer", "speed_median_s", "speed_90th_percentile_s")
# The measures shown without a mark: all but those and the cost, which is held to its limit rather (ADR 76).
UNMARKED = tuple(measure for measure in MEASURES if measure not in (*MARKED, COST))
# The confidence range a real move's must exclude no change from (ADR 66), and how many times whole clips are
# resampled for it: an unmeasured starting value (ADR 61).
CONFIDENCE = 0.95
RESAMPLES = 10_000


@dataclass(frozen=True)
class Move:
    """One measure of one Scenario on both sides, over the Test clips both sides scored it on, as the results file
    holds it: main's mean and the branch's, and the mean per-clip difference, branch minus main."""

    main: float
    branch: float
    difference: float


@dataclass(frozen=True)
class MarkedMove(Move):
    """A move on the headline or speed, with the 95% confidence range of its difference and whether that range
    excludes no change, so the move is real (ADR 66)."""

    range: tuple[float, float]
    real: bool


@dataclass(frozen=True)
class NotOnMain:
    """A measure main's code doesn't have yet, so nothing is compared (ADR 75), as the results file holds it, in a
    Move's shape: main's mean and the difference, None, and the branch's mean over the Test clips both sides scored,
    None when none had it."""

    branch: float | None
    main: None = None
    difference: None = None


@dataclass(frozen=True)
class ScenarioComparison:
    """One Scenario's comparison, as the results file holds it: how many Test clips both sides scored, each measure's
    move by its name, and each clip's difference in each measure, by the clip's name."""

    scenario: str
    test_clips: int
    moves: dict[str, Move | NotOnMain | None]
    differences: dict[str, dict[str, float | None]]


def compare(scenario: str, mains: Sequence[ClipResult], branches: Sequence[ClipResult]) -> ScenarioComparison:
    """Scenario `scenario`'s comparison of the branch's scored Test clips, `branches`, with main's, `mains`, clip by
    clip over the clips both scored. A move on the headline or speed is real when the 95% confidence range of its mean
    per-clip difference, from resampling whole clips, excludes zero (ADR 66). A measure main's code doesn't have yet,
    as any of `mains` says, is NotOnMain."""
    by_name = {clip.name: clip for clip in mains}
    pairs = [(by_name[clip.name], clip) for clip in branches if clip.name in by_name]
    not_on_main = not_measured(mains)
    moves = {
        measure: NotOnMain(_mean([branch for _, branch in pairs], measure))
        if measure in not_on_main
        else _move(pairs, measure, measure in MARKED)
        for measure in MEASURES
    }
    differences = {
        branch.name: {measure: _difference(main, branch, measure) for measure in MEASURES} for main, branch in pairs
    }
    return ScenarioComparison(scenario, len(pairs), moves, differences)


def _mean(clips: Sequence[ClipResult], measure: str) -> float | None:
    values = [value for clip in clips if (value := getattr(clip, measure)) is not None]
    return float(np.mean(values)) if values else None


def _move(pairs: Sequence[tuple[ClipResult, ClipResult]], measure: str, marked: bool) -> Move | None:
    both = [
        (main_value, branch_value)
        for main, branch in pairs
        if (main_value := getattr(main, measure)) is not None and (branch_value := getattr(branch, measure)) is not None
    ]
    if not both:
        return None
    main_values, branch_values = np.array(both).T
    differences = branch_values - main_values
    means = float(np.mean(main_values)), float(np.mean(branch_values)), float(np.mean(differences))
    if not marked:
        return Move(*means)
    # Whole clips resampled with replacement, the same draws every run, so a run's marks are repeatable.
    draws = np.random.default_rng(0).integers(0, len(differences), (RESAMPLES, len(differences)))
    low, high = np.percentile(differences[draws].mean(axis=1), [50 * (1 - CONFIDENCE), 50 * (1 + CONFIDENCE)])
    return MarkedMove(*means, (float(low), float(high)), bool(low > 0 or high < 0))


def _difference(main: ClipResult, branch: ClipResult, measure: str) -> float | None:
    main_value, branch_value = getattr(main, measure), getattr(branch, measure)
    return None if main_value is None or branch_value is None else branch_value - main_value
