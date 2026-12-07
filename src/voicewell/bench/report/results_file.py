"""The one module that knows the results file's layout. The Bench reads it back only for Watching, to know a run's
language, candidate build, start and branch (ADR 159): an agent compares two runs by reading their two files
(ADR 144)."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from voicewell.bench.checkout import CheckedOut
from voicewell.bench.hearings import KOREAN
from voicewell.bench.scoring import ClipResult, Found, NotScored, ScenarioResult
from voicewell.hearing import PLACE_LIMIT_SAMPLES
from voicewell.hearing.candidates import Candidate

# A run's results file, in its Report's folder.
RESULTS = "results.json"


def write(
    folder: Path,
    ran_at: datetime,
    took: timedelta,
    checked_out: CheckedOut,
    test_clip_set: str,
    found: Found,
    home_shelf_bytes: int,
    candidate: Candidate,
) -> None:
    cards = sorted({clip.card for scenario in found.scenarios for clip in scenario.test_clips})
    results = {
        "started_at": ran_at.isoformat(),
        "took_seconds": took.total_seconds(),
        "branch": checked_out.branch,
        "commit": checked_out.commit,
        "uncommitted_changes": checked_out.uncommitted_changes,
        "clips": "Quick look",
        "candidate": candidate.name,
        # So a run read as heard writes the file every run wrote before translating (spec #470).
        **({"translated_into": KOREAN} if found.translated else {}),
        "test_clip_set": test_clip_set,
        "measures": [measure.name for measure in found.measures],
        "played_with": {**found.played_with, "cards": cards},
        "place_limit_samples": PLACE_LIMIT_SAMPLES,
        "scenarios": [_scenario_as_results(scenario) for scenario in found.scenarios],
        **({"translations_unscored": _as_results(found.translations_unscored)} if found.translated else {}),
        "names": {
            "named_right": found.named.named_right,
            "returning_words": found.named.returning_words,
            "named_right_words": found.named.named_right_words,
            "named_wrong": found.named.named_wrong,
            "words": found.named.words,
            "named_wrong_words": found.named.named_wrong_words,
        },
        "home_shelf_bytes": home_shelf_bytes,
    }
    (folder / RESULTS).write_text(json.dumps(results, indent=1))


@dataclass(frozen=True)
class RunRead:
    """What Watching knows of a run from its results file: whether it was translated, the name of the candidate build
    it heard as, None for a run kept before its file named one, when it started and its branch."""

    translated: bool
    candidate: str | None
    started_at: datetime
    branch: str


def read(folder: Path) -> RunRead:
    """The run whose results file is in `folder`, as Watching knows it."""
    results = json.loads((folder / RESULTS).read_text())
    return RunRead(
        "translated_into" in results,
        results.get("candidate"),
        datetime.fromisoformat(results["started_at"]),
        results["branch"],
    )


def _as_results(unscored: Sequence[NotScored]) -> list[dict[str, str]]:
    """Each of `unscored` as a results file holds it."""
    return [{"name": clip.name, "scenario": clip.scenario, "why": clip.why} for clip in unscored]


def _scenario_as_results(scenario: ScenarioResult) -> dict[str, object]:
    return {
        "scenario": scenario.scenario,
        **{measure.name: value for measure, value in scenario.figures.items()},
        "overheard_copy_words": scenario.overheard_copy_words,
        "limits": {
            measure.name: None if (value := scenario[measure]) is None else measure.limit_mark(value)
            for measure in scenario.figures
            if measure.limit is not None
        },
        "test_clips": [_clip_as_results(clip) for clip in scenario.test_clips],
    }


def _clip_as_results(clip: ClipResult) -> dict[str, object]:
    return {
        "name": clip.name,
        **{measure.name: value for measure, value in clip.measures.items()},
        "words_said": clip.score.words_said,
        **clip.counts,
        "largest_place_gap_samples": clip.largest_place_gap_samples,
        "place_gap_warning": clip.place_gap_warning,
        "card": clip.card,
    }
