"""A run's comparison with the last run, the last whole run of its part kept in the Mac's runs, written last, which makes
its folder whole: for agents, each figure that moved, by Condition and Clip; for the owner, comparison.md, each
Condition's and Clip's Metrics, last run → this run. With no last run, each figure is shown as it is. Nothing passes or
fails. Also how both benchmarks say a Metric's figures."""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from voicewell.benchmark.part import Identity, Metrics
from voicewell.benchmark.stopped import Stopped

RESULTS = "results.json"
# The Config a run played, as its results keep it: its file's name, None for the shipped Config's, and whether it is the
# shipped Config.
CONFIG_PLAYED = "config"
_COMPARISON = "comparison.json"
_COMPARISON_SAID = "comparison.md"
# The line a run with no last run to compare with says first.
NO_LAST_RUN = "No last run of this part was kept, so this run is compared with nothing."


@dataclass(frozen=True)
class LastRun:
    """The last run a run is compared with: its folder's name, when it started playing, and the code it played."""

    run: str
    started_at: str
    commit: str
    unsaved_changes: bool

    @staticmethod
    def of(run: str, results: Mapping[str, Any]) -> "LastRun":
        """The run named `run` that kept `results`, as a later run names it."""
        return LastRun(run, results["started_at"], results["commit"], results["unsaved_changes"])

    def said(self) -> str:
        """The one line naming it, for the owner."""
        played = datetime.fromisoformat(self.started_at)
        unsaved = " with unsaved changes" if self.unsaved_changes else ""
        return (
            f"Compared with run {self.run}, the last kept of this part, played {played:%Y-%m-%d %H:%M} on commit "
            f"{self.commit[:7]}{unsaved}."
        )


def last_run(runs: Path, identity: Identity) -> Path | None:
    """The folder of the run in `runs` that started last of those kept whole that played `identity`, its part in its
    Translation direction, if any; None for no such run, never a run stopped part-way."""
    whole = [
        folder
        for folder in (runs.iterdir() if runs.is_dir() else ())
        if (folder / RESULTS).is_file() and (folder / _COMPARISON).is_file()
    ]
    played = {folder: results_of(folder) for folder in whole}
    alike = [folder for folder, results in played.items() if identity.kept_by(results)]
    return max(alike, key=lambda folder: datetime.fromisoformat(played[folder]["started_at"]), default=None)


def compared_with(folder: Path, last: Path | None, took_seconds: float, metrics: Metrics) -> None:
    """Keeps in `folder` what moved since the run in `last`, None for none, naming it, and that said for the owner by
    `metrics`, told the run took `took_seconds`."""
    now = results_of(folder)
    if last is None:
        named, then, first_line = None, None, NO_LAST_RUN
    else:
        then = results_of(last)
        named = LastRun.of(last.name, then)
        first_line = named.said()
    comparison = {"last_run": None if named is None else vars(named)} | _compared(metrics.identity, then, now)
    said = _said(metrics, then, now, comparison, took_seconds)
    (folder / _COMPARISON_SAID).write_text(f"{first_line}\n{config_said(now)}\n\n{said}")
    (folder / _COMPARISON).write_text(json.dumps(comparison, indent=1) + "\n")


def kept_whole(folder: Path) -> tuple[dict[str, Any], LastRun | None]:
    """The results of the run kept whole in `folder`, and the last run it was compared with, None for none. Raises
    Stopped, in one line, for a run folder holding neither, or a run stopped before comparing."""
    if not (folder / RESULTS).is_file():
        raise Stopped(f"{folder.name} kept no results, so there is nothing to view.")
    if not (folder / _COMPARISON).is_file():
        raise Stopped(f"{folder.name} stopped before it was compared, so there is nothing to view.")
    named = json.loads((folder / _COMPARISON).read_text())["last_run"]
    return results_of(folder), None if named is None else LastRun(**named)


def config_said(results: Mapping[str, Any]) -> str:
    """The one line naming the Config the run that kept `results` played, and whether it is the shipped one."""
    played = results.get(CONFIG_PLAYED)
    if played is None:
        return "Played before runs kept their Config."
    if played["name"] is None:
        return "Played the shipped Config."
    return f"Played the Config {played['name']}, {'the same as' if played['shipped'] else 'not'} the shipped one."


def results_of(folder: Path) -> dict[str, Any]:
    """The results of the run in `folder`."""
    results: dict[str, Any] = json.loads((folder / RESULTS).read_text())
    return results


def comparison_said(folder: Path) -> str:
    """The comparison kept in `folder`, as said for the owner."""
    return (folder / _COMPARISON_SAID).read_text()


def _compared(identity: Identity, last: dict[str, Any] | None, now: dict[str, Any]) -> dict[str, Any]:
    """The part `identity` names, and its direction, None for none; and every figure of `now` differing from the `last`
    run's, by Condition and Clip; none with no last run."""
    played = {"part": identity.part, "direction": identity.direction}
    conditions: list[dict[str, Any]] = []
    clips: list[dict[str, Any]] = []
    if last is None:
        return {"played": played, "conditions": conditions, "clips": clips}
    was = by_condition(last)
    for condition in now["conditions"]:
        then = was.get(condition["condition"], {})
        if changed := _moved(then, condition):
            conditions.append({"condition": condition["condition"], "moved": changed})
        clips_then = {clip["name"]: clip for clip in then.get("clips", ())}
        for clip in condition["clips"]:
            if changed := _moved(clips_then.get(clip["name"], {}), clip):
                clips.append({"condition": condition["condition"], "name": clip["name"], "moved": changed})
    return {"played": played, "conditions": conditions, "clips": clips}


def _said(
    metrics: Metrics,
    last: dict[str, Any] | None,
    now: dict[str, Any],
    comparison: dict[str, Any],
    took_seconds: float,
) -> str:
    """For the owner: each Condition's `metrics` then each of its Clips', last run → this run, or as they are with no
    `last` run; then how the run played, and how long it took, `took_seconds`."""
    was = None if last is None else by_condition(last)
    clips = {clip["name"] for condition in now["conditions"] for clip in condition["clips"]}
    lines = [metrics.said(len(clips))]
    for condition in now["conditions"]:
        then = None if was is None else was.get(condition["condition"], {})
        lines += ["", f"**{condition['condition']}** ({counted(len(condition['clips']), 'Clip')})"]
        lines += metrics.condition_said(then, condition)
        clips_then = None if then is None else {clip["name"]: clip for clip in then.get("clips", ())}
        for clip in condition["clips"]:
            clip_then = None if clips_then is None else clips_then.get(clip["name"], {})
            lines.append(f"  - {clip['name']}: {'; '.join(metrics.clip_said(clip_then, clip))}")
    lines.append("")
    if last is not None:
        changed = len(comparison["conditions"]) + len(comparison["clips"])
        lines.append("- Nothing moved." if not changed else f"- {counted(changed, 'Condition or Clip')} moved.")
    lines += metrics.run_said(now)
    lines.append(f"- The run took {round(took_seconds):d} s, {round(now['took_seconds']):d} s of it playing.")
    return "\n".join(lines) + "\n"


def by_condition(results: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The figures of each Condition a run's `results` keep, by the Condition's name."""
    return {condition["condition"]: condition for condition in results["conditions"]}


def number_said(value: float | None) -> str:
    """A figure's value as said beside its name, to two places, or none."""
    return "none" if value is None else f"{round(value, 2):g}"


def counted(number: float, thing: str) -> str:
    """`number` of `thing`, as said: "1 Clip", "3 voices"."""
    return f"{number_said(number)} {thing}{'s' * (number != 1)}"


def percent_said(share: float | None) -> str:
    """A share as said, to a tenth of a percent, such as 72.7%, or none."""
    return "none" if share is None else f"{round(100 * share, 1):g}%"


def seconds_said(value: float | None) -> str:
    """Seconds as said, such as 3.12 s, or none."""
    return "none" if value is None else f"{number_said(value)} s"


# A figure of a Condition or Clip as said, from its figures in one run.
type FigureSaid = Callable[[dict[str, Any]], str]


def figure_said(said: Callable[[Any], str], metric: str, figure: str | None = None) -> FigureSaid:
    """A Metric's `figure`, or a Clip's one figure of `metric` for None, as `said` says it."""
    return lambda figures: said(figures.get(metric) if figure is None else figures.get(metric, {}).get(figure))


def beside(then: dict[str, Any] | None, now: dict[str, Any], figure: FigureSaid) -> str:
    """`figure` of the figures `now` as said, after the last run's, `then`, when it differs: "75% → 80%"; alone with no
    last run, None."""
    last, said = None if then is None else figure(then), figure(now)
    return said if last is None or last == said else f"{last} → {said}"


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
