"""Findings: everything a Bench run found, a full run or a Quick look alike, worked out in one place from how its Test
clips played, for the Report to keep in the results file and the summary to word, neither knowing how it was worked
out: each Scenario's scores, with no score across Scenarios, and each ADR 100 limit passed or broken; and each clip whose
Transcript couldn't be scored, a Bench bug, and why.

Its one ask is `found`. What it answers, `Found`, holds every figure the Report and the summary lay out, so a new
Measure in Replaying's `MEASURES` reaches both through here with no edit to either."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from voicewell.bench.replaying import (
    ClipResult,
    Played,
    ScenarioResult,
    TestClip,
    Unscored,
)
from voicewell.bench.run_record import Clips


@dataclass(frozen=True)
class NotScored:
    """A Test clip of a Scenario that wasn't scored because its Transcript couldn't be scored, which correct scoring
    never meets, a Bench bug (ADR 142), and why."""

    name: str
    scenario: str
    why: str


@dataclass(frozen=True)
class Found:
    """What a Bench run found: which Test clips it chose, `clips`, and how many it played, `played`; what they were
    `played_with`; its `scenarios`' scores, each from its scored clips; and each clip `not_scored`, and why."""

    clips: Clips
    played: int
    played_with: Mapping[str, object]
    scenarios: Sequence[ScenarioResult]
    not_scored: Sequence[NotScored]


def found(clips: Clips, by_scenario: Mapping[str, Sequence[TestClip]], played: Played) -> Found:
    """What the run that chose `clips` and played them, `by_scenario`, by its Scenario's name, found, as `played` holds
    them: a clip unscored is a Bench bug (ADR 142)."""
    scenarios, not_scored = _scored(played.clips, by_scenario)
    return Found(
        clips,
        sum(map(len, by_scenario.values())),
        played.played_with,
        scenarios,
        not_scored,
    )


def _scored(
    played: Mapping[str, ClipResult | Unscored], by_scenario: Mapping[str, Sequence[TestClip]]
) -> tuple[list[ScenarioResult], list[NotScored]]:
    """Each Scenario's results of `by_scenario`, from how its clips `played`, by name, and the clips not scored and
    why."""
    results = []
    unscored = []
    for scenario, clips in by_scenario.items():
        scored_clips = []
        for clip in clips:
            match played[clip.name]:
                case Unscored(why):
                    unscored.append(NotScored(clip.name, clip.scenario, why))
                case ClipResult() as result:
                    scored_clips.append(result)
        results.append(ScenarioResult.of(scenario, scored_clips))
    return results, unscored
