"""The one module that knows the results file's layout. It is never read back by the Bench: an agent compares two
runs by reading their two files (ADR 144)."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from voicewell.bench.checkout import CheckedOut
from voicewell.bench.replaying import KOREAN, ClipResult, Found, NotScored, ScenarioResult
from voicewell.bench.run_record import Clips
from voicewell.hearing import PLACE_LIMIT_SAMPLES

# A run's results file, in its Report's folder.
RESULTS = "results.json"


@dataclass(frozen=True)
class Naming:
    ran_at: datetime
    took: timedelta
    checked_out: CheckedOut
    test_clip_set: str
    clips: Clips


def write(folder: Path, naming: Naming, found: Found, home_shelf_bytes: int) -> None:
    cards = sorted({clip.card for scenario in found.scenarios for clip in scenario.test_clips})
    results = {
        "started_at": naming.ran_at.isoformat(),
        "took_seconds": naming.took.total_seconds(),
        "branch": naming.checked_out.branch,
        "commit": naming.checked_out.commit,
        "uncommitted_changes": naming.checked_out.uncommitted_changes,
        "clips": naming.clips.value,
        # So a run read as heard writes the file every run wrote before translating (spec #470).
        **({"translated_into": KOREAN} if found.translated else {}),
        "test_clip_set": naming.test_clip_set,
        "measures": [measure.name for measure in found.measures],
        "played_with": {**found.played_with, "cards": cards},
        "place_limit_samples": PLACE_LIMIT_SAMPLES,
        "scenarios": [_scenario_as_results(scenario) for scenario in found.scenarios],
        "not_scored": _as_results(found.not_scored),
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


def _as_results(not_scored: Sequence[NotScored]) -> list[dict[str, str]]:
    """Each of `not_scored` as a results file holds it."""
    return [{"name": clip.name, "scenario": clip.scenario, "why": clip.why} for clip in not_scored]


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
        "words_said": clip.words_said,
        **clip.counts,
        "largest_place_gap_samples": clip.largest_place_gap_samples,
        "place_gap_warning": clip.place_gap_warning,
        "card": clip.card,
    }
