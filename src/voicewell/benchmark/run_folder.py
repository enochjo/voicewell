"""A run folder: what a run played, its results and any file kept beside them, then its comparison with the earlier
run, the last whole run of the same part kept in the Mac's runs, for agents and for the owner (ADR 180). The folder is
kept only if whole; its comparison, written last, is what makes it whole."""

import contextlib
import json
import shutil
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from voicewell.benchmark.played_run import PlayedRun
from voicewell.benchmark.stopped import Stopped

_RESULTS = "results.json"
_COMPARISON = "comparison.json"
_COMPARISON_SAID = "comparison.md"
# A folder kept by the Benchmark when it played the code before and after a change, holding each apart.
_TWO_SIDED = "after"
# The line a run with no earlier run to compare with says first.
NO_EARLIER = "No earlier run of this part was kept, so this run is compared with nothing."


@dataclass(frozen=True)
class PlayedOn:
    """The code a run played: the commit its working copy was at, and whether it held unsaved changes besides."""

    commit: str
    unsaved_changes: bool


@dataclass(frozen=True)
class Earlier:
    """The earlier run a run is compared with: its folder's name, when it started playing, and the code it played."""

    run: str
    started_at: str
    commit: str
    unsaved_changes: bool

    @staticmethod
    def of(run: str, results: Mapping[str, Any]) -> "Earlier":
        """The run named `run` that kept `results`, as a later run names it."""
        return Earlier(run, results["started_at"], results["commit"], results["unsaved_changes"])

    def said(self) -> str:
        """The one line naming it, for the owner."""
        played = datetime.fromisoformat(self.started_at)
        unsaved = " with unsaved changes" if self.unsaved_changes else ""
        return (
            f"Compared with run {self.run}, the last kept of this part, played {played:%Y-%m-%d %H:%M} on commit "
            f"{self.commit[:7]}{unsaved}."
        )


type Compared = Callable[[dict[str, Any] | None, dict[str, Any]], dict[str, Any]]
type Said = Callable[[dict[str, Any] | None, dict[str, Any], dict[str, Any], float], str]


@contextlib.contextmanager
def kept_only_if_whole(folder: Path) -> Iterator[None]:
    """Removes `folder` if the block raises, so a run that stopped keeps nothing."""
    try:
        yield
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def earlier_run(runs: Path, part: str, direction: str | None) -> Path | None:
    """The folder of the run in `runs` that started last of those kept whole that played `part`, in `direction` for
    the Translation benchmark, else None; None for no such run, never a run stopped part-way or kept two-sided."""
    whole = [
        folder
        for folder in (runs.iterdir() if runs.is_dir() else ())
        if (folder / _RESULTS).is_file() and (folder / _COMPARISON).is_file()
    ]
    played = {folder: results_of(folder) for folder in whole}
    alike = [
        folder
        for folder, results in played.items()
        if results["part"] == part and results.get("direction") == direction
    ]
    return max(alike, key=lambda folder: datetime.fromisoformat(played[folder]["started_at"]), default=None)


def kept(folder: Path, played: PlayedRun, results: Mapping[str, Any], played_on: PlayedOn) -> None:
    """Keeps `played` in `folder`: in its results `results` first, then the code it played, and each file beside."""
    (folder / _RESULTS).write_text(json.dumps({**results, **vars(played_on), **played.results}, indent=1) + "\n")
    for name, text in played.beside.items():
        (folder / name).write_text(text)


def compared_with(folder: Path, earlier: Path | None, took_seconds: float, compared: Compared, said: Said) -> None:
    """Keeps in `folder` what `compared` finds moved since the run in `earlier`, None for none, naming it, and what
    `said` says of it, told the run took `took_seconds`."""
    now = results_of(folder)
    if earlier is None:
        named, then, first_line = None, None, NO_EARLIER
    else:
        then = results_of(earlier)
        named = Earlier.of(earlier.name, then)
        first_line = named.said()
    comparison = {"earlier": None if named is None else vars(named)} | compared(then, now)
    (folder / _COMPARISON_SAID).write_text(f"{first_line}\n\n{said(then, now, comparison, took_seconds)}")
    (folder / _COMPARISON).write_text(json.dumps(comparison, indent=1) + "\n")


def kept_whole(folder: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """The results and comparison of the run kept whole in `folder`. Raises Stopped, in one line, for a run folder
    holding neither, or kept two-sided, or a run stopped before comparing."""
    if not (folder / _RESULTS).is_file():
        if (folder / _TWO_SIDED).is_dir():
            raise Stopped(
                f"{folder.name} played the code before and after a change, which this Viewer no longer shows: play it "
                "again."
            )
        raise Stopped(f"{folder.name} kept no results, so there is nothing to view.")
    if not (folder / _COMPARISON).is_file():
        raise Stopped(f"{folder.name} stopped before it was compared, so there is nothing to view.")
    return results_of(folder), json.loads((folder / _COMPARISON).read_text())


def results_of(folder: Path) -> dict[str, Any]:
    """The results of the run in `folder`."""
    results: dict[str, Any] = json.loads((folder / _RESULTS).read_text())
    return results


def comparison_said(folder: Path) -> str:
    """The comparison kept in `folder`, as said for the owner."""
    return (folder / _COMPARISON_SAID).read_text()
