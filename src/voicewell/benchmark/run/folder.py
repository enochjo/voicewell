"""A run's folder: what it played and its results, its Viewer file, a copy of its Config, and its comparison with the last
run, written last, which makes the folder whole. Only here are its files, and what its results say of the run besides its
figures, known."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property
from pathlib import Path
from typing import Any

from voicewell.benchmark.parts import Identity, Metrics, metrics_of
from voicewell.benchmark.run import comparison
from voicewell.benchmark.run.played import PlayedConfig, PlayedOn
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.viewer_file import LAYOUT, ViewerFile, read_as, written

_RESULTS = "results.json"
_VIEWER_FILE = "viewer.json"
_CONFIG = "config.toml"
_COMPARISON = "comparison.json"
_COMPARISON_SAID = "comparison.md"


@dataclass(frozen=True)
class PlayedBy:
    """What played a run: when it started playing and how many seconds it took; its code; and its Config."""

    began: datetime
    took_seconds: float
    code: PlayedOn
    config: PlayedConfig


@dataclass(frozen=True)
class RunFolder:
    """The folder `path` of a run kept whole."""

    path: Path

    @staticmethod
    def last(runs: Path, identity: Identity) -> "RunFolder | None":
        """Of the runs in `runs` that played `identity`, the one that started last; None for no such run, never a run
        stopped part-way."""
        kept = [RunFolder(path) for path in (runs.iterdir() if runs.is_dir() else ())]
        alike = [run for run in kept if run._missing() is None and identity.kept_by(run.results)]
        return max(alike, key=lambda run: datetime.fromisoformat(run.results["started_at"]), default=None)

    @staticmethod
    def whole(path: Path) -> "RunFolder":
        """The run kept whole in `path`. Raises Stopped, in one line, for a run folder holding no results, or a run stopped
        before it was compared."""
        run = RunFolder(path)
        if (missing := run._missing()) is not None:
            raise Stopped(f"{path.name} {missing}, so there is nothing to view.")
        return run

    @staticmethod
    def keep(
        path: Path, identity: Identity, played_by: PlayedBy, figures: Mapping[str, Any], viewed: ViewerFile
    ) -> None:
        """Keeps in `path` a run of `identity`, played by `played_by`, not yet compared: its `figures`, and `viewed`."""
        results = {
            **identity.kept(),
            "config": {"name": played_by.config.name, "shipped": played_by.config.shipped},
            "started_at": played_by.began.isoformat(),
            "took_seconds": played_by.took_seconds,
            "commit": played_by.code.commit,
            "unsaved_changes": played_by.code.unsaved_changes,
            **figures,
        }
        (path / _RESULTS).write_text(json.dumps(results, indent=1) + "\n")
        (path / _VIEWER_FILE).write_text(written(viewed))
        (path / _CONFIG).write_text(played_by.config.text)

    def compare(self, last: "RunFolder | None", took_seconds: float) -> None:
        """Compares the run just kept with `last`, None for none, told it took `took_seconds` in all; which makes its folder
        whole."""
        then = None if last is None else last.results
        named = None if last is None else {"run": last.path.name, **{key: last.results[key] for key in _NAMING}}
        moved = comparison.moved(self.metrics.identity, then, self.results)
        said = comparison.said(self.metrics, then, self.results, moved, took_seconds)
        (self.path / _COMPARISON_SAID).write_text(f"{_compared_with(named)}\n{self.config_said}\n\n{said}")
        (self.path / _COMPARISON).write_text(json.dumps({"last_run": named, **moved}, indent=1) + "\n")

    @cached_property
    def results(self) -> dict[str, Any]:
        """All its results keep: how it was played, and its figures by Condition and Clip."""
        results: dict[str, Any] = json.loads((self.path / _RESULTS).read_text())
        return results

    @property
    def metrics(self) -> Metrics:
        """How its results are read."""
        return metrics_of(self.results)

    @property
    def comparison_said(self) -> str:
        """Its comparison with the last run, as said for the owner."""
        return (self.path / _COMPARISON_SAID).read_text()

    @property
    def config_said(self) -> str:
        """The one line naming the Config it played, and whether it is the shipped one."""
        played = self.results["config"]
        if played["name"] is None:
            return "Played the shipped Config."
        return f"Played the Config {played['name']}, {'the same as' if played['shipped'] else 'not'} the shipped one."

    def viewer_file(self) -> ViewerFile:
        """Its Viewer file; raises Stopped, in one line, when it isn't in this Viewer's layout."""
        try:
            return read_as(ViewerFile, (self.path / _VIEWER_FILE).read_text())
        except (FileNotFoundError, ValueError) as unreadable:
            raise Stopped(
                f"{self.path.name} has no Viewer file in layout {LAYOUT}, the only one this Viewer reads; play it again "
                "to view it."
            ) from unreadable

    def compared_with(self) -> "tuple[RunFolder | None, str]":
        """The last run it was compared with, from its own folder beside it, and the line naming it; None, and a line saying
        so, when there was none or its folder is gone."""
        named = json.loads((self.path / _COMPARISON).read_text())["last_run"]
        if named is None:
            return None, _compared_with(None)
        last = self.path.parent / named["run"]
        if last.is_dir():
            return RunFolder(last), _compared_with(named)
        gone = f"Run {last.name}, which this run was compared with, is no longer kept, so it is compared with nothing."
        return None, gone

    def _missing(self) -> str | None:
        """What stops it being whole, as said of it; None for nothing."""
        if not (self.path / _RESULTS).is_file():
            return "kept no results"
        return None if (self.path / _COMPARISON).is_file() else "stopped before it was compared"


# What a run's results say of it that names it, beside its folder, as its comparison keeps the last run.
_NAMING = ("started_at", "commit", "unsaved_changes")


def _compared_with(named: Mapping[str, Any] | None) -> str:
    """The one line naming the last run, for the owner, or saying there is none."""
    if named is None:
        return "No last run of this part was kept, so this run is compared with nothing."
    unsaved = " with unsaved changes" if named["unsaved_changes"] else ""
    return (
        f"Compared with run {named['run']}, the last kept of this part, played "
        f"{datetime.fromisoformat(named['started_at']):%Y-%m-%d %H:%M} on commit {named['commit'][:7]}{unsaved}."
    )
