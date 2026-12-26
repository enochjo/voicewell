from collections.abc import Mapping
from dataclasses import dataclass

from voicewell.benchmark.parts.metric import Scores
from voicewell.benchmark.parts.part import Metrics
from voicewell.benchmark.run.results import KeptCondition, RunResults
from voicewell.benchmark.said import counted


@dataclass(frozen=True)
class Moves:
    conditions: tuple[Mapping[str, object], ...]
    clips: tuple[Mapping[str, object], ...]


def moves(last: RunResults | None, *, now: RunResults) -> Moves:
    if last is None:
        return Moves((), ())
    return Moves(
        tuple(
            {"condition": condition.name, "moved": changed}
            for condition in now.conditions
            if (changed := _moved(last.of_condition(condition.name), this_run=condition.scores))
        ),
        tuple(
            {"condition": condition.name, "name": clip.name, "moved": changed}
            for condition in now.conditions
            for clip in condition.clips
            if (changed := _moved(last.of_clip(condition.name, name=clip.name), this_run=clip.scores))
        ),
    )


def said(metrics: Metrics, last: RunResults | None, *, now: RunResults, moved: Moves) -> list[str]:
    clips = {clip.name for condition in now.conditions for clip in condition.clips}
    identity = metrics.identity
    translated = "" if identity.direction is None else f", translated {identity.direction.said()}"
    benchmark = f"The {identity.part.capitalize()} benchmark"
    lines = [f"**{benchmark}** ({counted(len(clips), 'Clip')}, each in its Conditions{translated})"]
    for condition in now.conditions:
        lines += _condition_said(metrics, last, condition)
    lines.append("")
    if last is not None:
        changed = len(moved.conditions) + len(moved.clips)
        lines.append("- Nothing moved." if not changed else f"- {counted(changed, 'Condition or Clip')} moved.")
    return lines


def _condition_said(metrics: Metrics, last: RunResults | None, condition: KeptCondition) -> list[str]:
    then = None if last is None else last.of_condition(condition.name)
    figures = (metric.condition_said(then, condition=condition.scores) for metric in metrics.every)
    lines = ["", f"**{condition.name}** ({counted(len(condition.clips), 'Clip')})"]
    lines += [f"- {each}" for each in figures if each is not None]
    for clip in condition.clips:
        clip_then = None if last is None else last.of_clip(condition.name, name=clip.name)
        theirs = (metric.clip_said(clip_then, clip=clip.scores) for metric in metrics.every)
        lines.append(f"  - {clip.name}: {'; '.join(each for each in theirs if each is not None)}")
    return lines


def _moved(last_run: Scores, *, this_run: Scores) -> dict[str, object]:
    return {
        metric if figure is None else f"{metric}.{figure}": {
            "last_run": last_run.get((metric, figure)),
            "this_run": value,
        }
        for (metric, figure), value in this_run.items()
        if last_run.get((metric, figure)) != value
    }
