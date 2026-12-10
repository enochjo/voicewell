"""A Bench run's summary in plain English for the owner (ADR 140)."""

from collections.abc import Sequence
from datetime import timedelta
from pathlib import Path

from voicewell.bench.hearings import AsHeard, Translating
from voicewell.bench.scoring import (
    HEADLINE,
    Found,
    Measure,
    NamesFound,
    NotScored,
    ScenarioResult,
    TRANSLATION_CEILING,
    TRANSLATION_CLOSENESS,
    TRANSLATION_TRUE_WORDS,
    figured,
    held_to_a_limit,
    unmarked,
)
from voicewell.hearing import PLACE_LIMIT_SAMPLES
from voicewell.hearing.candidates import TODAY, Candidate

# Past this many bytes on the Home shelf, the summary warns of its cost (ADR 120).
HOME_SHELF_WARNING_BYTES = 15_000_000_000


def summary_of(
    branch: str, when: str, found: Found, home_shelf_bytes: int, folder: Path, took: timedelta, candidate: Candidate
) -> str:
    """The summary of a run on `branch` that started `when`, as a person reads a time, and took `took`: what it found
    Scenario by Scenario and held to ADR 100's limits, how its voices were named, what the Home shelf holds, any
    warnings, and the `folder` its Report is kept in."""
    of = "" if candidate == TODAY else f" of the candidate {candidate.name}"
    translated: str
    match found.reading:
        case AsHeard():
            translated = ""
        case Translating(named=named):
            translated = f", translated into {named},"
    lines = [
        f"# Quick look{of}{translated} on {branch}, {when}",
        "",
        *_scenarios_said(found.scenarios, unmarked(found.measures), held_to_a_limit(found.measures)),
        "",
        _named_said(found.named),
    ]
    full = home_shelf_bytes > HOME_SHELF_WARNING_BYTES
    held = f"The Home shelf holds {home_shelf_bytes / 1e9:.1f} GB"
    lines += ["", f"{held}."]
    warned = _warned(found.scenarios, found.translations_unscored)
    if full:
        # Tigris's price, as ADR 120 gives it.
        warned.append(
            f"- {held}, past {HOME_SHELF_WARNING_BYTES / 1e9:.0f} GB: at about 2 cents a GB a month, it costs about "
            f"${home_shelf_bytes / 1e9 * 0.02:.2f} a month (ADR 120)."
        )
    if warned:
        lines += ["", "Warnings:", "", *warned]
    minutes, seconds = divmod(int(took.total_seconds()), 60)
    lines += [
        "",
        f"The results file and this summary are in {folder}.",
        f"The run took {minutes} min {seconds} s.",
    ]
    return "\n".join(lines) + "\n"


def _named_said(named: NamesFound) -> str:
    right, wrong = figured("{:.1%}", named.named_right), figured("{:.1%}", named.named_wrong)
    return (
        f"Across the whole run, {right} of returning people's words were shown under their own name at Final (Named "
        f"right), and {wrong} of all words were ever shown under a name not their speaker's (Named wrong)."
    )


def _scenarios_said(results: Sequence[ScenarioResult], beside: Sequence[Measure], held: Sequence[Measure]) -> list[str]:
    lines = []
    for result in results:
        lines.append(f"- {result.scenario}: {HEADLINE.said(result[HEADLINE])}.")
        cards = dict.fromkeys(clip.card for clip in result.test_clips)
        lines.append(f"- {result.scenario}: heard on the {' and the '.join(cards)}.")
        lines.append(f"- {result.scenario}: {', '.join(measure.said(result[measure]) for measure in beside)}.")
        if (gaps := _gaps_said(result)) is not None:
            lines.append(f"- {result.scenario}: {gaps}.")
    lines += ["", "Held to ADR 100's limits:", ""]
    lines += [
        f"- {result.scenario}: {measure.said_with_its_limit(result[measure])}."
        for measure in held
        for result in results
    ]
    return lines


def _gaps_said(result: ScenarioResult) -> str | None:
    """None unless all three were scored (#534)."""
    whole, live, ceiling = (
        result.figures.get(measure) for measure in (TRANSLATION_CLOSENESS, TRANSLATION_TRUE_WORDS, TRANSLATION_CEILING)
    )
    if whole is None or live is None or ceiling is None:
        return None
    hearing, translating = live - whole, ceiling - live
    more = "hearing loses more" if hearing > translating else "translating live loses more"
    return (
        f"hearing {_loses(hearing)} points of Translation closeness (the whole system against the true words "
        f"translated live), and translating live {_loses(translating)} (the true words translated live against the "
        f"all-at-once ceiling): {more}"
    )


def _loses(points: float) -> str:
    return f"loses {points:.1f}" if points >= 0 else f"gains {-points:.1f}"


def _warned(results: Sequence[ScenarioResult], translations_unscored: Sequence[NotScored]) -> list[str]:
    return [
        *(
            f"- {clip.name} replayed with a beat {clip.largest_place_gap_samples} samples from where its Recorded "
            f"hearing kept it, past half the limit of {PLACE_LIMIT_SAMPLES}."
            for result in results
            for clip in result.test_clips
            if clip.place_gap_warning
        ),
        *(f"- A translation left unscored, not a broken limit: {clip.why}." for clip in translations_unscored),
    ]
