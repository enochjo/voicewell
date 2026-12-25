import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import datetime
from functools import cached_property
from pathlib import Path

from starlette.applications import Starlette

from voicewell.benchmark.mac import Stopped
from voicewell.benchmark.parts import metrics_of
from voicewell.benchmark.parts.part import Identity, Metrics
from voicewell.benchmark.run import comparison
from voicewell.benchmark.run.played import PlayedConfig, PlayedOn
from voicewell.benchmark.run.results import RunResults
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
    began: datetime
    took_seconds: float
    code: PlayedOn
    config: PlayedConfig


@dataclass(frozen=True)
class _LastRun:
    run: str
    started_at: str
    commit: str
    unsaved_changes: bool

    def said(self) -> str:
        unsaved = " with unsaved changes" if self.unsaved_changes else ""
        return (
            f"Compared with run {self.run}, the last kept of this part, played "
            f"{datetime.fromisoformat(self.started_at):%Y-%m-%d %H:%M} on commit {self.commit[:7]}{unsaved}."
        )


@dataclass(frozen=True)
class RunFolder:
    path: Path

    @staticmethod
    def last(runs: Path, identity: Identity) -> "RunFolder | None":
        kept = [RunFolder(path) for path in (runs.iterdir() if runs.is_dir() else ()) if _missing(path) is None]
        alike = [run for run in kept if run.results.are_of(identity)]
        return max(alike, key=lambda run: run.results.started_at, default=None)

    @staticmethod
    def named(name: str, runs: Path) -> "RunFolder":
        path = Path(name) if Path(name).is_dir() else runs / name
        if not path.is_dir():
            raise Stopped(f"No run {name} in the Benchmark folder's runs, nor such a folder.")
        if (missing := _missing(path)) is not None:
            raise Stopped(f"{path.name} {missing}, so there is nothing to view.")
        return RunFolder(path)

    def keep(self, identity: Identity, played_by: PlayedBy, figures: Mapping[str, object], viewed: ViewerFile) -> None:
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

    def compare(self, last: "RunFolder | None", took_seconds: float, run_said: Iterable[str]) -> None:
        then, now = None if last is None else last.results, self.results
        moved = comparison.moves(then, now)
        named = None if last is None else _as_last_run(last)
        lines = [
            _NOTHING_TO_COMPARE if named is None else named.said(),
            now.config_said,
            "",
            *comparison.said(self.metrics, then, now, moved),
            *run_said,
            f"- The run took {round(took_seconds):d} s, {round(now.took_seconds):d} s of it playing.",
        ]
        (self.path / _COMPARISON_SAID).write_text("\n".join(lines) + "\n")
        compared = {
            "last_run": None if named is None else asdict(named),
            "played": {"part": now.part, "direction": now.direction},
            **asdict(moved),
        }
        (self.path / _COMPARISON).write_text(json.dumps(compared, indent=1) + "\n")

    @cached_property
    def results(self) -> RunResults:
        return RunResults.read((self.path / _RESULTS).read_text())

    @property
    def metrics(self) -> Metrics:
        return metrics_of(self.results.direction)

    @property
    def comparison_said(self) -> str:
        return (self.path / _COMPARISON_SAID).read_text()

    def viewer_page(self) -> Starlette:
        this = _kept(self)
        if this is None:
            raise Stopped(f"{self.path.name} has no Viewer file today's Viewer reads; play it again to view it.")
        last, compared_with = self._compared_with()
        return viewer_page(self.metrics, compared_with, last, this)

    def _compared_with(self) -> tuple[KeptRun | None, str]:
        named = json.loads((self.path / _COMPARISON).read_text())["last_run"]
        if named is None:
            return None, _NOTHING_TO_COMPARE
        last = _LastRun(**named)
        if (kept := _kept(RunFolder(self.path.parent / last.run))) is not None:
            return kept, last.said()
        return None, f"Run {last.run}, which this run was compared with, can't be shown any more."


_NOTHING_TO_COMPARE = "No last run of this part was kept, so this run is compared with nothing."


def _as_last_run(run: RunFolder) -> _LastRun:
    code = run.results.code
    return _LastRun(run.path.name, run.results.started_at.isoformat(), code.commit, code.unsaved_changes)


def _kept(run: RunFolder) -> KeptRun | None:
    try:
        file = read_any_version((run.path / _VIEWER_FILE).read_text(), ViewerFile)
        return KeptRun(run.path.name, run.results.config_said, run.results.conditions, file)
    except (FileNotFoundError, ValueError):
        return None


def _missing(run: Path) -> str | None:
    if not (run / _RESULTS).is_file():
        return "kept no results"
    return None if (run / _COMPARISON).is_file() else "stopped before it was compared"
