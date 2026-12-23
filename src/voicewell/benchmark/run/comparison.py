"""A run's figures beside the last run's: for agents, each that moved, by Condition and Clip; for the owner, each
Condition's and Clip's Metrics, last run → this run; and for the Viewer, how each a Condition is judged by moved. With no
last run, each figure is as it is. Nothing passes or fails."""

from collections.abc import Iterable, Mapping
from typing import Any

from voicewell.benchmark.parts import Identity, Metrics
from voicewell.benchmark.parts.metric import WholeRunMark, counted


def moved(identity: Identity, last: dict[str, Any] | None, now: dict[str, Any]) -> dict[str, Any]:
    """The part `identity` names, and its direction, None for none; and every figure of the results `now` differing from the
    `last` run's, by Condition and Clip; none with no last run."""
    direction = None if identity.direction is None else str(identity.direction)
    played = {"part": identity.part, "direction": direction}
    conditions: list[dict[str, Any]] = []
    clips: list[dict[str, Any]] = []
    if last is None:
        return {"played": played, "conditions": conditions, "clips": clips}
    was = _by(last["conditions"], "condition")
    for condition in now["conditions"]:
        then = was.get(condition["condition"], {})
        if changed := _moved(then, condition):
            conditions.append({"condition": condition["condition"], "moved": changed})
        clips_then = _by(then.get("clips", ()), "name")
        for clip in condition["clips"]:
            if changed := _moved(clips_then.get(clip["name"], {}), clip):
                clips.append({"condition": condition["condition"], "name": clip["name"], "moved": changed})
    return {"played": played, "conditions": conditions, "clips": clips}


def said(
    metrics: Metrics,
    last: dict[str, Any] | None,
    now: dict[str, Any],
    differing: dict[str, Any],
    took_seconds: float,
) -> str:
    """For the owner: each Condition's `metrics` then each of its Clips', last run → this run, or as they are with no
    `last` run; how many moved, `differing` as `moved` gives it; how the run played; and that it took `took_seconds`."""
    was = None if last is None else _by(last["conditions"], "condition")
    clips = {clip["name"] for condition in now["conditions"] for clip in condition["clips"]}
    identity = metrics.identity
    translated = "" if identity.direction is None else f", translated {identity.direction.said()}"
    benchmark = f"The {identity.part.capitalize()} benchmark"
    lines = [f"**{benchmark}** ({counted(len(clips), 'Clip')}, each in its Conditions{translated})"]
    for condition in now["conditions"]:
        then = None if was is None else was.get(condition["condition"], {})
        lines += ["", f"**{condition['condition']}** ({counted(len(condition['clips']), 'Clip')})"]
        figures = (metric.condition_said(then, condition) for metric in metrics.every)
        lines += [f"- {each}" for each in figures if each is not None]
        clips_then = None if then is None else _by(then.get("clips", ()), "name")
        for clip in condition["clips"]:
            clip_then = None if clips_then is None else clips_then.get(clip["name"], {})
            theirs = (metric.clip_said(clip_then, clip) for metric in metrics.every)
            lines.append(f"  - {clip['name']}: {'; '.join(each for each in theirs if each is not None)}")
    lines.append("")
    if last is not None:
        changed = len(differing["conditions"]) + len(differing["clips"])
        lines.append("- Nothing moved." if not changed else f"- {counted(changed, 'Condition or Clip')} moved.")
    lines += metrics.run_said(now)
    lines.append(f"- The run took {round(took_seconds):d} s, {round(now['took_seconds']):d} s of it playing.")
    return "\n".join(lines) + "\n"


def marks(metrics: Metrics, last: dict[str, Any] | None, now: dict[str, Any]) -> tuple[WholeRunMark, ...]:
    """How each figure `metrics` are judged by moved in `now` since the `last` run, by Condition; with no last run, each
    has none of its figures."""
    was = None if last is None else _by(last["conditions"], "condition")
    return tuple(
        mark
        for condition in now["conditions"]
        for metric in metrics.every
        for mark in metric.marks(None if was is None else was.get(condition["condition"], {}), condition)
    )


def _by(kept: Iterable[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    """What results keep one after another, by what each keeps as `key`."""
    return {each[key]: each for each in kept}


def _moved(last_run: Mapping[str, Any], this_run: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Each figure of `this_run` differing from `last_run`'s, by its name, a Metric's as `<Metric>.<figure>`, with
    both values."""
    was = _figures(last_run)
    return {
        name: {"last_run": was.get(name), "this_run": value}
        for name, value in _figures(this_run).items()
        if was.get(name) != value
    }


def _figures(results: Mapping[str, Any]) -> dict[str, Any]:
    figures: dict[str, Any] = {}
    for name, value in results.items():
        if isinstance(value, dict):
            figures |= {f"{name}.{figure}": each for figure, each in value.items()}
        elif isinstance(value, int | float) and not isinstance(value, bool):
            figures[name] = value
    return figures
