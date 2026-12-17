"""A run folder: a side played before the change and after it, each in its own folder with its results, then their
comparison beside them, for agents and for the owner. The folder is kept only if whole. A before side played fresh is
kept for reuse by a later run asking the same of the same code, unless the run keeps none."""

import contextlib
import json
import shutil
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from voicewell.clock import Clock

BEFORE = "before"
AFTER = "after"
# Each side's results, in its side's folder.
RESULTS = "results.json"
# Where a before side is kept for reuse, in the Mac's Benchmark folder, each in a folder named by what it must match,
# holding the side and the run it was played in.
_KEPT_BEFORE_SIDES = "before-sides"
_KEPT_FROM = "run"
_COMPARISON = "comparison.json"
_COMPARISON_SAID = "comparison.md"


@dataclass(frozen=True)
class Before:
    """Where a run's before side came from: the `commit` before is; the run a kept before was played in, `kept_from`,
    else None; and how long playing before fresh took, else None."""

    commit: str
    kept_from: str | None
    played_fresh_seconds: float | None

    @staticmethod
    def of(folder: Path) -> "Before":
        """Where the before side of the run in `folder` came from. Raises FileNotFoundError for a run stopped before
        comparing its sides."""
        written = comparison_of(folder)[BEFORE]
        return Before(written["commit"], written["kept_from"], written["played_fresh_seconds"])

    def said(self, played: str) -> list[str]:
        """Where before came from, for the owner, a kept before having played the same `played` on its commit."""
        where = f"- Before is commit {self.commit[:7]}; after is the working copy as it was."
        if self.kept_from is not None:
            where += (
                f" The before side was kept from run {self.kept_from}, which played the same {played} on that commit."
            )
        if self.played_fresh_seconds is None:
            return [where]
        return [
            where,
            f"- This run played before fresh, as none was kept for this commit and these {played}; that took "
            f"{round(self.played_fresh_seconds):d} s, which isn't part of the run's time.",
        ]


@dataclass(frozen=True)
class Sides:
    """How a run plays its two sides: before by the code at `commit`, copied from the one kept as `kept_as` in the
    Mac's Benchmark folder, `benchmark_folder`, if there, else played by `plays_before` and kept; or, for `kept_as`
    None, always played and never kept; after by `plays_after`."""

    commit: str
    benchmark_folder: Path
    kept_as: str | None
    plays_before: Callable[[Path], None]
    plays_after: Callable[[Path], None]


type Compared = Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]
type Said = Callable[[dict[str, Any], dict[str, Any], dict[str, Any], Before, float], str]


@contextlib.contextmanager
def kept_only_if_whole(folder: Path) -> Iterator[None]:
    """Removes `folder` if the block raises, so a run that stopped keeps nothing."""
    try:
        yield
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def played_and_compared(
    folder: Path, run: str, sides: Sides, readied: timedelta, clock: Clock, compared: Compared, said: Said
) -> None:
    """Plays `sides` into `folder`, of the run `run`, and keeps what `compared` finds moved and `said` says of it, told
    how long the run took: `readied`, then playing, but for before played fresh."""
    began = clock.now()
    before = _played_sides(folder, run, sides, clock)
    took = (readied + (clock.now() - began)).total_seconds() - (before.played_fresh_seconds or 0.0)
    before_results, after_results = results_of(folder, BEFORE), results_of(folder, AFTER)
    comparison = _written(before) | compared(before_results, after_results)
    (folder / _COMPARISON).write_text(json.dumps(comparison, indent=1) + "\n")
    (folder / _COMPARISON_SAID).write_text(said(before_results, after_results, comparison, before, took))


def _played_sides(folder: Path, run: str, sides: Sides, clock: Clock) -> Before:
    kept = None if sides.kept_as is None else sides.benchmark_folder / _KEPT_BEFORE_SIDES / sides.kept_as
    kept_from: str | None = None
    took: float | None = None
    if kept is not None and kept.exists():
        shutil.copytree(kept / BEFORE, folder / BEFORE)
        kept_from = (kept / _KEPT_FROM).read_text()
    else:
        began = clock.now()
        sides.plays_before(folder / BEFORE)
        took = (clock.now() - began).total_seconds()
    sides.plays_after(folder / AFTER)
    if kept is not None and took is not None:
        # Made whole under another name first, so a run stopped part-way never leaves half a side to be reused.
        keeping = kept.with_name(f"{kept.name}.keeping")
        shutil.rmtree(keeping, ignore_errors=True)
        shutil.copytree(folder / BEFORE, keeping / BEFORE)
        (keeping / _KEPT_FROM).write_text(run)
        keeping.rename(kept)
    return Before(sides.commit, kept_from, took)


def results_of(folder: Path, side: str) -> dict[str, Any]:
    """The results of `side` played in `folder`."""
    results: dict[str, Any] = json.loads((folder / side / RESULTS).read_text())
    return results


def comparison_of(folder: Path) -> dict[str, Any]:
    """The comparison kept in `folder`. Raises FileNotFoundError for a run stopped before comparing its sides."""
    comparison: dict[str, Any] = json.loads((folder / _COMPARISON).read_text())
    return comparison


def comparison_said(folder: Path) -> str:
    """The comparison kept in `folder`, as said for the owner."""
    return (folder / _COMPARISON_SAID).read_text()


def _written(before: Before) -> dict[str, Any]:
    return {
        BEFORE: {
            "commit": before.commit,
            "results": f"{BEFORE}/{RESULTS}",
            "kept_from": before.kept_from,
            "played_fresh_seconds": before.played_fresh_seconds,
        },
        AFTER: {"results": f"{AFTER}/{RESULTS}"},
    }
