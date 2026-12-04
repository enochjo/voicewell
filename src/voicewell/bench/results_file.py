"""The results file: what a Bench run found, a full run or a Quick look alike, kept in its Report's folder for agents to
read, and the one module that knows its layout, down to each Scenario's and each Test clip's results. It is written
once per run and never read back by the Bench (spec #433): an agent compares two runs by reading their two files.

A results file holds what was played: when the run started and how long it took, the branch, the commit and whether
the checkout had changes not yet committed, a Quick look or a full run, the Test clip set's fingerprint, the Measures
scored and what the clips were played with; each Scenario's results, with each ADR 100 limit
marked passed or broken, and each Test clip's results; and each clip not scored, and why."""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from voicewell.bench.checkout import CheckedOut
from voicewell.bench.findings import Found
from voicewell.bench.replaying import HELD_TO_A_LIMIT, MEASURES, ClipResult, ScenarioResult
from voicewell.bench.run_record import Clips
from voicewell.hearing import PLACE_LIMIT_SAMPLES

# A run's results file, in its Report's folder.
RESULTS = "results.json"


@dataclass(frozen=True)
class Naming:
    """What names a run in its results file: when it started, `ran_at`, and how long it `took`; what the checkout it
    played held, `checked_out`; and the set it played, kept under `test_clip_set`, of which it chose `clips`."""

    ran_at: datetime
    took: timedelta
    checked_out: CheckedOut
    test_clip_set: str
    clips: Clips


def write(folder: Path, naming: Naming, found: Found, home_shelf_bytes: int) -> None:
    """Writes the results file of the run named by `naming` in `folder`, as it `found` them: as the module says, with
    its clips' largest place gaps against the limit (ADR 141), and how many bytes the Home shelf holds, `home_shelf_bytes`."""
    cards = sorted({clip.card for scenario in found.scenarios for clip in scenario.test_clips})
    results = {
        "started_at": naming.ran_at.isoformat(),
        "took_seconds": naming.took.total_seconds(),
        "branch": naming.checked_out.branch,
        "commit": naming.checked_out.commit,
        "uncommitted_changes": naming.checked_out.uncommitted_changes,
        "clips": naming.clips.value,
        "test_clip_set": naming.test_clip_set,
        "measures": [measure.name for measure in MEASURES],
        "played_with": {**found.played_with, "cards": cards},
        "place_limit_samples": PLACE_LIMIT_SAMPLES,
        "scenarios": [_scenario_as_results(scenario) for scenario in found.scenarios],
        "not_scored": [{"name": clip.name, "scenario": clip.scenario, "why": clip.why} for clip in found.not_scored],
        "home_shelf_bytes": home_shelf_bytes,
    }
    (folder / RESULTS).write_text(json.dumps(results, indent=1))


def _scenario_as_results(scenario: ScenarioResult) -> dict[str, object]:
    """One Scenario's results as a results file holds them: each measure's figure, each count totalled, each ADR 100
    limit marked passed or broken, null when the Scenario has no figure for its measure, and each clip's results as
    `_clip_as_results` writes them."""
    return {
        "scenario": scenario.scenario,
        **{measure.name: value for measure, value in scenario.figures.items()},
        **scenario.totals,
        "limits": {
            measure.name: None if (value := scenario[measure]) is None else measure.limit_mark(value)
            for measure in HELD_TO_A_LIMIT
        },
        "test_clips": [_clip_as_results(clip) for clip in scenario.test_clips],
    }


def _clip_as_results(clip: ClipResult) -> dict[str, object]:
    """One Test clip's results as a results file holds them, each measure not measured, and each count behind it, as
    null (ADR 142)."""
    return {
        "name": clip.name,
        **{measure.name: value for measure, value in clip.measures.items()},
        "words_said": clip.words_said,
        **clip.counts,
        "largest_place_gap_samples": clip.largest_place_gap_samples,
        "place_gap_warning": clip.place_gap_warning,
        "card": clip.card,
    }
