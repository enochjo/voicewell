"""The one module that knows the results file's layout. The Bench never reads it back: an agent compares two runs by
reading their two files, and Watching reads the Watching file, which names its own run."""

import json
from dataclasses import asdict
from collections.abc import Sequence
from datetime import datetime, timedelta

from voicewell.bench.checkout import CheckedOut
from voicewell.bench.hearings import AsHeard, Translating
from voicewell.bench.scoring import ClipResult, Found, NotScored, ScenarioResult, held_to_a_limit
from voicewell.hearing import PLACE_LIMIT_SAMPLES
from voicewell.candidates import Candidate


def written(
    ran_at: datetime,
    took: timedelta,
    checked_out: CheckedOut,
    test_clip_set_fingerprint: str,
    found: Found,
    home_shelf_bytes: int,
    candidate: Candidate,
) -> str:
    """The results file of a run that started at `ran_at`, took `took` and found `found`, playing the Test clip set
    `test_clip_set_fingerprint` as `candidate`, with the Home shelf then holding `home_shelf_bytes`."""
    cards = sorted({clip.card for scenario in found.scenarios for clip in scenario.test_clips})
    # So a run read as heard writes the file every run wrote before translating.
    translated_into: dict[str, str]
    translated_only: dict[str, object]
    match found.reading:
        case AsHeard():
            translated_into, translated_only = {}, {}
        case Translating(into=into):
            translated_into = {"translated_into": into}
            translated_only = {
                "translations_unscored": _as_results(found.translations_unscored),
                "judge_dollars": found.judge_dollars,
            }
    results = {
        "started_at": ran_at.isoformat(),
        "took_seconds": took.total_seconds(),
        "branch": checked_out.branch,
        "commit": checked_out.commit,
        "uncommitted_changes": checked_out.uncommitted_changes,
        "clips": "Quick look",
        "candidate": candidate.name,
        **translated_into,
        "test_clip_set": test_clip_set_fingerprint,
        "measures": [measure.name for measure in found.measures],
        "played_with": {**asdict(found.played_with), "cards": cards},
        "place_limit_samples": PLACE_LIMIT_SAMPLES,
        "scenarios": [_scenario_as_results(scenario) for scenario in found.scenarios],
        **translated_only,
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
    return json.dumps(results, indent=1)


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
            for measure in held_to_a_limit(list(scenario.figures))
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
