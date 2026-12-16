"""The comparison of a Diarization run's two sides: for agents, each figure that moved, by Condition and Clip,
pointing at both results files; for the owner, each Condition's Metrics, median and minimum, and each Clip's, before →
after with what moved. Nothing passes or fails."""

from typing import Any

from voicewell.benchmark.diarization.guessing import guesses_asked
from voicewell.benchmark.diarization.metrics import COVERAGE, PURITY, SPEAKER_COUNT_ERROR
from voicewell.benchmark.diarization.viewer import count_said, percent_said
from voicewell.benchmark.metric import counted, moved, number_said
from voicewell.benchmark.run_folder import Before


def compared(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Every figure differing between `before` and `after`, by Condition and Clip."""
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
    return {"conditions": conditions, "clips": clips}


def said(
    before: dict[str, Any], after: dict[str, Any], comparison: dict[str, Any], where: Before, took_seconds: float
) -> str:
    """For the owner: each Condition's Metrics then each of its Clips', before → after; then where before came from,
    `where`, how guesses were asked, and how long the run took, `took_seconds`."""
    was = {condition["condition"]: condition for condition in before["conditions"]}
    clips = {clip["name"] for condition in after["conditions"] for clip in condition["clips"]}
    lines = [f"**The Diarization benchmark** ({counted(len(clips), 'Clip')}, each in its Conditions)"]
    for condition in after["conditions"]:
        then = was[condition["condition"]]
        lines += ["", f"**{condition['condition']}** ({counted(len(condition['clips']), 'Clip')})"]
        for metric in (COVERAGE, PURITY):
            if metric in condition:
                median, minimum = (
                    _beside(percent_said(then[metric][figure]), percent_said(condition[metric][figure]))
                    for figure in ("median", "minimum")
                )
                lines.append(f"- {metric}: median {median}, minimum {minimum}")
        count = condition[SPEAKER_COUNT_ERROR]
        median, farthest = (
            _beside(_voices(then, figure), _voices(condition, figure))
            for figure in ("voices_median", "voices_farthest")
        )
        lines.append(
            f"- {SPEAKER_COUNT_ERROR}: {counted(count['speakers'], 'speaker')}, median {median}, farthest {farthest}"
        )
        clips_then = {clip["name"]: clip for clip in then["clips"]}
        for clip in condition["clips"]:
            clip_then = clips_then[clip["name"]]
            shares = [
                f"{metric} {_beside(percent_said(clip_then[metric]), percent_said(clip[metric]))}"
                for metric in (COVERAGE, PURITY)
                if metric in clip
            ]
            count_then = _beside(_count(clip_then), _count(clip))
            lines.append(f"  - {clip['name']}: {'; '.join([*shares, count_then])}")
    lines.append("")
    lines += where.said("Clips")
    changed = len(comparison["conditions"]) + len(comparison["clips"])
    lines.append("- Nothing moved." if not changed else f"- {counted(changed, 'Condition or Clip')} moved.")
    lines += _guesses_said(before, after)
    lines.append(f"- The run took {round(took_seconds):d} s, {round(after['took_seconds']):d} s of it playing after.")
    return "\n".join(lines) + "\n"


def _beside(before: str, after: str) -> str:
    """`after` as said, after `before` when it differs: "75% → 80%"."""
    return after if before == after else f"{before} → {after}"


def _voices(condition: dict[str, Any], figure: str) -> str:
    return counted(condition[SPEAKER_COUNT_ERROR][figure], "voice")


def _count(clip: dict[str, Any]) -> str:
    return count_said(clip["speakers"], clip["voices"])


def _guesses_said(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """How each side asked the translator for guesses: remembered, each with the same fixed wait, so differences come
    from the code; and how many were asked fresh."""
    now, was = guesses_asked(after), guesses_asked(before)
    lines = [
        f"- Stored model outputs were replayed, and Haiku's guesses remembered, each arriving "
        f"{number_said(now.wait_s)} s after it was asked for."
    ]
    if was.fresh or now.fresh:
        lines.append(
            f"- Haiku was asked {was.fresh} fresh for before and {now.fresh} fresh for after; the rest were remembered."
        )
    if was.failed or now.failed:
        lines.append(f'- Haiku gave no reply to {now.failed} of after\'s guesses; those "…" stayed unguessed.')
    return lines
