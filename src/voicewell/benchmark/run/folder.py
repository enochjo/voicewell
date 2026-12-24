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

from starlette.applications import Starlette

from voicewell.benchmark.mac import Stopped
from voicewell.benchmark.parts import metrics_of
from voicewell.benchmark.parts.part import Identity, Metrics
from voicewell.benchmark.run import comparison
from voicewell.benchmark.run.played import PlayedConfig, PlayedOn
from voicewell.benchmark.viewer.kept import ViewerFile
from voicewell.benchmark.viewer.served import KeptRun, viewer_page
from voicewell.shared.wire import read_any_version, written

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
        alike = [
            run
            for run in kept
            if run._missing() is None  # noqa: SLF001 - a RunFolder too, as ruff can't tell in a comprehension
            and identity.kept_by(run.results)
        ]
        return max(alike, key=lambda run: datetime.fromisoformat(run.results["started_at"]), default=None)

    @staticmethod
    def named(name: str, runs: Path) -> "RunFolder":
        """The run kept whole in the folder `name`, or named so in `runs`. Raises Stopped for no such run, one holding no results,
        or one stopped before it was compared."""
        path = Path(name) if Path(name).is_dir() else runs / name
        if not path.is_dir():
            raise Stopped(f"No run {name} in the Benchmark folder's runs, nor such a folder.")
        run = RunFolder(path)
        if (missing := run._missing()) is not None:
            raise Stopped(f"{path.name} {missing}, so there is nothing to view.")
        return run

    def keep(self, identity: Identity, played_by: PlayedBy, figures: Mapping[str, Any], viewed: ViewerFile) -> None:
        """Keeps in it a run of `identity`, played by `played_by`, not yet compared: its `figures`, and `viewed`."""
        results = {
            **identity.kept(),
            "config": {"name": played_by.config.name, "shipped": played_by.config.shipped},
            "started_at": played_by.began.isoformat(),
            "took_seconds": played_by.took_seconds,
            "commit": played_by.code.commit,
            "unsaved_changes": played_by.code.unsaved_changes,
            **figures,
        }
        (self.path / _RESULTS).write_text(json.dumps(results, indent=1) + "\n")
        (self.path / _VIEWER_FILE).write_text(written(viewed))
        (self.path / _CONFIG).write_text(played_by.config.text)

    def compare(self, last: "RunFolder | None", took_seconds: float) -> None:
        """Compares the run just kept with `last`, None for none, told it took `took_seconds` in all; which makes its folder
        whole."""
        then = None if last is None else last.results
        named = None if last is None else {"run": last.path.name, **{key: last.results[key] for key in _NAMING}}
        moved = comparison.moved(self.metrics.identity, then, self.results)
        said = comparison.said(self.metrics, then, self.results, moved, took_seconds)
        (self.path / _COMPARISON_SAID).write_text(f"{_compared_with(named)}\n{self._config_said}\n\n{said}")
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

    def viewer_page(self) -> Starlette:
        """Its Viewer, beside the last run it was compared with, if that can still be shown. Raises Stopped when it has no Viewer
        file today's Viewer reads."""
        this = self._kept()
        if this is None:
            raise Stopped(f"{self.path.name} has no Viewer file today's Viewer reads; play it again to view it.")
        last, compared_with = self._compared_with()
        return viewer_page(self.path.name, self.metrics, compared_with, self._config_said, last, this)

    def _kept(self) -> KeptRun | None:
        """What it kept, or None once its folder is gone, or when its Viewer file is one of an older shape."""
        try:
            return KeptRun(self.results, read_any_version((self.path / _VIEWER_FILE).read_text(), ViewerFile))
        except (FileNotFoundError, ValueError):
            return None

    @property
    def _config_said(self) -> str:
        """The one line naming the Config it played, and whether it is the shipped one."""
        played = self.results["config"]
        if played["name"] is None:
            return "Played the shipped Config."
        return f"Played the Config {played['name']}, {'the same as' if played['shipped'] else 'not'} the shipped one."

    def _compared_with(self) -> tuple[KeptRun | None, str]:
        """The last run it was compared with, from its own folder beside it, and the line naming it; None, and a line saying
        so, when there was none or it can't be shown any more."""
        named = json.loads((self.path / _COMPARISON).read_text())["last_run"]
        if named is None:
            return None, _compared_with(None)
        last = RunFolder(self.path.parent / named["run"])
        if (kept := last._kept()) is not None:
            return kept, _compared_with(named)
        return None, f"Run {named['run']}, which this run was compared with, can't be shown any more."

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
