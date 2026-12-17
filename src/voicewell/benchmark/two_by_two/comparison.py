"""A run's comparison with the earlier run of its part, if one was kept: for agents, what the run played and each figure
that moved, by Condition and Clip; for the owner, each Condition's Metrics of that part, median and minimum or worst, and
each Clip's, earlier → now with what moved. A Condition or Clip the earlier run didn't play shows its figures then as
none. With no earlier run, each figure is shown as it is. Nothing passes or fails."""

from collections.abc import Callable
from typing import Any

from voicewell.benchmark.two_by_two.hand_offs import HAND_OFFS
from voicewell.benchmark.two_by_two.guessing import GUESSES, TRANSLATION_REQUESTS, requests_made
from voicewell.benchmark.two_by_two.metrics import (
    COVERAGE,
    LATENCY,
    NORMALIZED_ERASURE,
    PURITY,
    QUALITY_ESTIMATE,
    SPEAKER_COUNT_ERROR,
    TRANSLATION,
    by_condition,
)
from voicewell.benchmark.two_by_two.translating import TranslationDirection
from voicewell.benchmark.two_by_two.viewer import count_said, percent_said
from voicewell.benchmark.metric import counted, moved, number_said


def compared(earlier: dict[str, Any] | None, now: dict[str, Any]) -> dict[str, Any]:
    """The part `now` played, and its direction, None for none; and every figure of `now` differing from the `earlier`
    run's, by Condition and Clip; none with no earlier run."""
    played = {"part": now["part"], "direction": now.get("direction")}
    conditions: list[dict[str, Any]] = []
    clips: list[dict[str, Any]] = []
    if earlier is None:
        return {"played": played, "conditions": conditions, "clips": clips}
    was = by_condition(earlier)
    for condition in now["conditions"]:
        then = was.get(condition["condition"], {})
        if changed := moved(then, condition):
            conditions.append({"condition": condition["condition"], "moved": changed})
        clips_then = {clip["name"]: clip for clip in then.get("clips", ())}
        for clip in condition["clips"]:
            if changed := moved(clips_then.get(clip["name"], {}), clip):
                clips.append({"condition": condition["condition"], "name": clip["name"], "moved": changed})
    return {"played": played, "conditions": conditions, "clips": clips}


def said(earlier: dict[str, Any] | None, now: dict[str, Any], comparison: dict[str, Any], took_seconds: float) -> str:
    """For the owner: each Condition's Metrics of the part played then each of its Clips', earlier → now, or as they are
    with no `earlier` run; then how Haiku was asked, and how long the run took, `took_seconds`."""
    was = None if earlier is None else by_condition(earlier)
    clips = {clip["name"] for condition in now["conditions"] for clip in condition["clips"]}
    translated = now["part"] == TRANSLATION
    if translated:
        source, target = now["direction"].split("→")
        title = (
            f"**The Translation benchmark** ({counted(len(clips), 'Clip')}, each in its Conditions, translated "
            f"{TranslationDirection(source, target).said()})"
        )
    else:
        title = f"**The Diarization benchmark** ({counted(len(clips), 'Clip')}, each in its Conditions)"
    lines = [title]
    for condition in now["conditions"]:
        then = None if was is None else was.get(condition["condition"], {})
        lines += ["", f"**{condition['condition']}** ({counted(len(condition['clips']), 'Clip')})"]
        lines += _translation_said(then, condition) if translated else _diarization_said(then, condition)
        clips_then = None if then is None else {clip["name"]: clip for clip in then.get("clips", ())}
        for clip in condition["clips"]:
            clip_then = None if clips_then is None else clips_then.get(clip["name"], {})
            figures = _clip_translation(clip_then, clip) if translated else _clip_diarization(clip_then, clip)
            lines.append(f"  - {clip['name']}: {'; '.join(figures)}")
    lines.append("")
    if earlier is not None:
        changed = len(comparison["conditions"]) + len(comparison["clips"])
        lines.append("- Nothing moved." if not changed else f"- {counted(changed, 'Condition or Clip')} moved.")
    lines += (
        [*_guesses_said(now), *_hand_offs_said(now)]
        if translated
        else ["- Stored model outputs were replayed; nothing was translated."]
    )
    lines.append(f"- The run took {round(took_seconds):d} s, {round(now['took_seconds']):d} s of it playing.")
    return "\n".join(lines) + "\n"


# A figure of a Condition or Clip as said, from its figures in one run.
type _Figure = Callable[[dict[str, Any]], str]


def _beside(then: dict[str, Any] | None, now: dict[str, Any], figure: _Figure) -> str:
    """`figure` of the figures `now` as said, after the earlier run's, `then`, when it differs: "75% → 80%"; alone with
    no earlier run, None."""
    earlier, said = None if then is None else figure(then), figure(now)
    return said if earlier is None or earlier == said else f"{earlier} → {said}"


def _diarization_said(then: dict[str, Any] | None, condition: dict[str, Any]) -> list[str]:
    """A Condition's Diarization Metrics, earlier → now."""
    lines = []
    for metric in (COVERAGE, PURITY):
        if metric in condition:
            median, minimum = (
                _beside(then, condition, _figure(percent_said, metric, figure)) for figure in ("median", "minimum")
            )
            lines.append(f"- {metric}: median {median}, minimum {minimum}")
    count = condition[SPEAKER_COUNT_ERROR]
    median, farthest = (
        _beside(then, condition, _figure(_voices, SPEAKER_COUNT_ERROR, figure))
        for figure in ("voices_median", "voices_farthest")
    )
    lines.append(
        f"- {SPEAKER_COUNT_ERROR}: {counted(count['speakers'], 'speaker')}, median {median}, farthest {farthest}"
    )
    return lines


def _translation_said(then: dict[str, Any] | None, condition: dict[str, Any]) -> list[str]:
    """A Condition's translation Metrics, earlier → now."""
    return [
        f"- {LATENCY}: {_median_and_worst(LATENCY, then, condition, 'median ')}",
        *(
            f"- {metric}: {_median_and_worst(metric, then, condition, 'median ')}"
            for metric in (NORMALIZED_ERASURE, QUALITY_ESTIMATE)
        ),
    ]


def _clip_diarization(then: dict[str, Any] | None, clip: dict[str, Any]) -> list[str]:
    """A Clip's Diarization Metrics, earlier → now."""
    shares = [
        f"{metric} {_beside(then, clip, _figure(percent_said, metric))}"
        for metric in (COVERAGE, PURITY)
        if metric in clip
    ]
    return [*shares, _beside(then, clip, _count)]


def _clip_translation(then: dict[str, Any] | None, clip: dict[str, Any]) -> list[str]:
    """A Clip's translation Metrics, earlier → now."""
    return [
        f"{LATENCY} {_median_and_worst(LATENCY, then, clip, '')}",
        f"{NORMALIZED_ERASURE} {_beside(then, clip, _figure(number_said, NORMALIZED_ERASURE))}",
        f"{QUALITY_ESTIMATE} {_median_and_worst(QUALITY_ESTIMATE, then, clip, '')}",
    ]


def _median_and_worst(metric: str, then: dict[str, Any] | None, now: dict[str, Any], median: str) -> str:
    """`metric`'s median and worst, earlier → now: "median 0 → 0.1, worst 0.2", Latency's in seconds; none where a run
    has none."""
    said, (median_figure, worst_figure) = (
        (_seconds, ("median_s", "worst_s")) if metric == LATENCY else (number_said, ("median", "worst"))
    )
    return ", ".join(
        f"{named}{_beside(then, now, _figure(said, metric, figure))}"
        for named, figure in ((median, median_figure), ("worst ", worst_figure))
    )


def _figure(said: Callable[[Any], str], metric: str, figure: str | None = None) -> _Figure:
    """A Metric's `figure`, or a Clip's one figure of `metric` for None, as `said` says it."""
    return lambda figures: said(figures.get(metric) if figure is None else figures.get(metric, {}).get(figure))


def _seconds(value: float | None) -> str:
    return "none" if value is None else f"{number_said(value)} s"


def _voices(voices: int | None) -> str:
    return "none" if voices is None else counted(voices, "voice")


def _count(clip: dict[str, Any]) -> str:
    return "none" if "voices" not in clip else count_said(clip["speakers"], clip["voices"])


def _hand_offs_said(now: dict[str, Any]) -> list[str]:
    """How many of the run's Clip plays took who-spoke-when's hand-off from the Mac's cache (ADR 179)."""
    counts = now[HAND_OFFS]
    plays = counts["played"] + counts["reused"]
    return [
        f"- Who-spoke-when's hand-off was reused from the Mac's cache for {counts['reused']} of the run's "
        f"{counted(plays, 'Clip play')}, hearing nothing for them; the rest played who-spoke-when and cached it."
    ]


def _guesses_said(now: dict[str, Any]) -> list[str]:
    """How the run asked Haiku for guesses and translations: remembered, each with the same fixed wait, so
    differences come from the code; and how many were asked fresh."""
    guesses = requests_made(now)
    assert guesses is not None, "the Translation benchmark guesses"
    lines = [
        f"- Stored model outputs were replayed, and Haiku's guesses and translations remembered, each arriving "
        f"{number_said(guesses.wait_s)} s after it was asked for."
    ]
    unanswered = {GUESSES: 'those "…" stayed unguessed', TRANSLATION_REQUESTS: "those words were asked about again"}
    for kind, asks in ((GUESSES, "guesses"), (TRANSLATION_REQUESTS, "Translation requests")):
        made = requests_made(now, kind)
        assert made is not None, "the Translation benchmark asks for both"
        if made.fresh:
            lines.append(f"- Haiku was asked {made.fresh} {asks} fresh; the rest were remembered.")
        if made.failed:
            lines.append(f"- Haiku gave no reply to {made.failed} of the run's {asks}; {unanswered[kind]}.")
    return lines
