"""The comparison of a run's two sides, each of one part of the Benchmark: for agents, what the run played and each
figure that moved, by Condition and Clip, pointing at both results files; for the owner, each Condition's Metrics of
that part, median and minimum or worst, and each Clip's, before → after with what moved. A before side played by code
that didn't translate shows each translation Metric as none. Nothing passes or fails."""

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
)
from voicewell.benchmark.two_by_two.translating import TranslationDirection
from voicewell.benchmark.two_by_two.viewer import count_said, percent_said
from voicewell.benchmark.metric import counted, moved, number_said
from voicewell.benchmark.run_folder import Before


def compared(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """The part `after` played, and its direction, None for none; and every figure of `after` differing from `before`,
    by Condition and Clip."""
    was = {condition["condition"]: condition for condition in before["conditions"]}
    conditions, clips = [], []
    for condition in after["conditions"]:
        then = was[condition["condition"]]
        if changed := moved(then, condition):
            conditions.append({"condition": condition["condition"], "moved": changed})
        clips_then = {clip["name"]: clip for clip in then["clips"]}
        for clip in condition["clips"]:
            if changed := moved(clips_then[clip["name"]], clip):
                clips.append({"condition": condition["condition"], "name": clip["name"], "moved": changed})
    played = {"part": after["part"], "direction": after.get("direction")}
    return {"played": played, "conditions": conditions, "clips": clips}


def said(
    before: dict[str, Any], after: dict[str, Any], comparison: dict[str, Any], where: Before, took_seconds: float
) -> str:
    """For the owner: each Condition's Metrics of the part played then each of its Clips', before → after; then where
    before came from, `where`, how Haiku was asked, and how long the run took, `took_seconds`."""
    was = {condition["condition"]: condition for condition in before["conditions"]}
    clips = {clip["name"] for condition in after["conditions"] for clip in condition["clips"]}
    translated = after["part"] == TRANSLATION
    if translated:
        source, target = after["direction"].split("→")
        title = (
            f"**The Translation benchmark** ({counted(len(clips), 'Clip')}, each in its Conditions, translated "
            f"{TranslationDirection(source, target).said()})"
        )
    else:
        title = f"**The Diarization benchmark** ({counted(len(clips), 'Clip')}, each in its Conditions)"
    lines = [title]
    for condition in after["conditions"]:
        then = was[condition["condition"]]
        lines += ["", f"**{condition['condition']}** ({counted(len(condition['clips']), 'Clip')})"]
        lines += _translation_said(then, condition) if translated else _diarization_said(then, condition)
        clips_then = {clip["name"]: clip for clip in then["clips"]}
        for clip in condition["clips"]:
            clip_then = clips_then[clip["name"]]
            figures = _clip_translation(clip_then, clip) if translated else _clip_diarization(clip_then, clip)
            lines.append(f"  - {clip['name']}: {'; '.join(figures)}")
    lines.append("")
    lines += where.said("Clips")
    changed = len(comparison["conditions"]) + len(comparison["clips"])
    lines.append("- Nothing moved." if not changed else f"- {counted(changed, 'Condition or Clip')} moved.")
    lines += (
        [*_guesses_said(before, after), *_hand_offs_said(before, after)]
        if translated
        else ["- Stored model outputs were replayed; nothing was translated."]
    )
    lines.append(f"- The run took {round(took_seconds):d} s, {round(after['took_seconds']):d} s of it playing after.")
    return "\n".join(lines) + "\n"


def _diarization_said(then: dict[str, Any], condition: dict[str, Any]) -> list[str]:
    """A Condition's Diarization Metrics, before → after."""
    lines = []
    for metric in (COVERAGE, PURITY):
        if metric in condition:
            median, minimum = (
                _beside(percent_said(then[metric][figure]), percent_said(condition[metric][figure]))
                for figure in ("median", "minimum")
            )
            lines.append(f"- {metric}: median {median}, minimum {minimum}")
    count = condition[SPEAKER_COUNT_ERROR]
    median, farthest = (
        _beside(_voices(then, figure), _voices(condition, figure)) for figure in ("voices_median", "voices_farthest")
    )
    lines.append(
        f"- {SPEAKER_COUNT_ERROR}: {counted(count['speakers'], 'speaker')}, median {median}, farthest {farthest}"
    )
    return lines


def _translation_said(then: dict[str, Any], condition: dict[str, Any]) -> list[str]:
    """A Condition's translation Metrics, before → after."""
    return [
        f"- {LATENCY}: {_latency(then, condition, 'median ')}",
        *(
            f"- {metric}: {_median_and_worst(metric, then, condition, 'median ')}"
            for metric in (NORMALIZED_ERASURE, QUALITY_ESTIMATE)
        ),
    ]


def _clip_diarization(then: dict[str, Any], clip: dict[str, Any]) -> list[str]:
    """A Clip's Diarization Metrics, before → after."""
    shares = [
        f"{metric} {_beside(percent_said(then[metric]), percent_said(clip[metric]))}"
        for metric in (COVERAGE, PURITY)
        if metric in clip
    ]
    return [*shares, _beside(_count(then), _count(clip))]


def _clip_translation(then: dict[str, Any], clip: dict[str, Any]) -> list[str]:
    """A Clip's translation Metrics, before → after."""
    return [
        f"{LATENCY} {_latency(then, clip, '')}",
        f"{NORMALIZED_ERASURE} {_beside(_number(then), _number(clip))}",
        f"{QUALITY_ESTIMATE} {_median_and_worst(QUALITY_ESTIMATE, then, clip, '')}",
    ]


def _beside(before: str, after: str) -> str:
    """`after` as said, after `before` when it differs: "75% → 80%"."""
    return after if before == after else f"{before} → {after}"


def _latency(before: dict[str, Any], after: dict[str, Any], median: str) -> str:
    """Latency's median and worst, before → after: "median 2.5 s → 3 s, worst 3 s"; none where a side has none."""
    return ", ".join(
        f"{said}{_beside(_seconds(before, figure), _seconds(after, figure))}"
        for said, figure in ((median, "median_s"), ("worst ", "worst_s"))
    )


def _seconds(figures: dict[str, Any], figure: str) -> str:
    value = figures.get(LATENCY, {}).get(figure)
    return "none" if value is None else f"{number_said(value)} s"


def _median_and_worst(metric: str, before: dict[str, Any], after: dict[str, Any], median: str) -> str:
    """`metric`'s median and worst, before → after: "median 0 → 0.1, worst 0.2"; none where a side has none."""
    return ", ".join(
        f"{said}{_beside(*(number_said(figures.get(metric, {}).get(figure)) for figures in (before, after)))}"
        for said, figure in ((median, "median"), ("worst ", "worst"))
    )


def _number(clip: dict[str, Any]) -> str:
    """A Clip's Normalized erasure as said, none where its side has none."""
    return number_said(clip.get(NORMALIZED_ERASURE))


def _voices(condition: dict[str, Any], figure: str) -> str:
    return counted(condition[SPEAKER_COUNT_ERROR][figure], "voice")


def _count(clip: dict[str, Any]) -> str:
    return count_said(clip["speakers"], clip["voices"])


def _hand_offs_said(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """How many Clip plays of each side took who-spoke-when's hand-off from the Mac's cache (ADR 179); before's only
    if its code caches it."""

    def reused(side: dict[str, Any]) -> tuple[int, int] | None:
        counts = side.get(HAND_OFFS)
        return None if counts is None else (counts["reused"], counts["played"] + counts["reused"])

    now, was = reused(after), reused(before)
    assert now is not None, "after is played by this code, which caches the hand-off"
    before_said = "" if was is None else f", and before for {was[0]} of its {was[1]}"
    return [
        f"- After reused who-spoke-when's hand-off from the Mac's cache for {now[0]} of its "
        f"{counted(now[1], 'Clip play')}, hearing nothing for them{before_said}; the rest played who-spoke-when and "
        "cached it."
    ]


def _guesses_said(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """How each side asked Haiku for guesses and translations: remembered, each with the same fixed wait, so
    differences come from the code; and how many were asked fresh."""
    now = requests_made(after)
    assert now is not None, "after is played by this code, which guesses"
    lines = [
        f"- Stored model outputs were replayed, and Haiku's guesses and translations remembered, each arriving "
        f"{number_said(now.wait_s)} s after it was asked for."
    ]
    unanswered = {GUESSES: 'those "…" stayed unguessed', TRANSLATION_REQUESTS: "those words were asked about again"}
    for kind, asks in ((GUESSES, "guesses"), (TRANSLATION_REQUESTS, "Translation requests")):
        was, now = requests_made(before, kind), requests_made(after, kind)
        fresh = 0 if now is None else now.fresh
        if was is None and fresh:
            lines.append(f"- Haiku was asked {fresh} {asks} fresh for after; before's code asked for none.")
        elif was is not None and (was.fresh or fresh):
            lines.append(
                f"- Haiku was asked {was.fresh} {asks} fresh for before and {fresh} fresh for after; the rest were "
                "remembered."
            )
        if now is not None and now.failed:
            lines.append(f"- Haiku gave no reply to {now.failed} of after's {asks}; {unanswered[kind]}.")
    return lines
