"""The Report: the folder a Bench run or Quick look leaves in the Mac's Bench folder's `runs`, and the one owner of
where things sit in it: a results file for agents, as `voicewell.bench.results_file` lays it out, and a summary for
the owner, as the summary's module words what the run found. A full run's folder is named by when it started and its
branch; a Quick look's sits in `runs`' `quick-looks` folder, so a full run never reads it for main's newest result. It
finds main's newest result among past runs' results files."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Self

from voicewell.bench import results_file
from voicewell.bench.findings import FullRunFound, QuickLookFound
from voicewell.bench.replaying import NoMainsResult, Played, WayOfHearing
from voicewell.bench.results_file import RESULTS, MainsResult, Naming
from voicewell.bench.summary import full_run_said, quick_look_said, when_said

# A run's summary, in its folder beside its results file.
SUMMARY = "summary.md"
# The folder in `runs` holding Quick looks' folders, which only Quick looks read for main's newest result.
QUICK_LOOKS = "quick-looks"


@dataclass(frozen=True)
class Report:
    """A finished Bench run's or Quick look's Report, as kept: its `folder`, holding its results file and summary, and the
    `summary` itself."""

    folder: Path
    summary: str


def mains_newest_result(runs: Path, fingerprint: str, *, quick_looks_too: bool) -> Played | NoMainsResult:
    """Main's newest result: main's side as the newest full run whose folder is in `runs` that kept one played it, or,
    when `quick_looks_too`, the newest such full run or Quick look, as `results_file.mains_result_in` reads it; a full
    run never reads a Quick look's, which holds only a few clips. NoMainsResult, saying why, when no run kept one, or
    when the newest one was played on another set than the one kept under `fingerprint`, or when a results file newer
    than any that kept one is in an older layout or holds other Measures than this code scores, which can't be read."""
    # The first run on a machine finds no `runs` yet, nor its first Quick look `quick-looks`.
    folders = [*_folders_in(runs), *(_folders_in(runs / QUICK_LOOKS) if quick_looks_too else [])]
    # A folder's name starts with when its run started.
    for folder in sorted(folders, key=lambda folder: folder.name, reverse=True):
        if folder.name == QUICK_LOOKS or not (folder / RESULTS).is_file():
            continue
        match results_file.mains_result_in(folder):
            case MainsResult(test_clip_set, played) if test_clip_set == fingerprint:
                return played
            case MainsResult():
                return NoMainsResult.ON_ANOTHER_SET
            case NoMainsResult() as unreadable:
                return unreadable
            case None:
                # This run kept no main's result: an older run may have.
                continue
    return NoMainsResult.NONE_KEPT


def _folders_in(folder: Path) -> list[Path]:
    """Every folder in `folder`; none when it isn't made yet."""
    return [inside for inside in folder.iterdir() if inside.is_dir()] if folder.is_dir() else []


@dataclass(frozen=True)
class _ReportToKeep:
    """A Report, kept in `folder`: of the run on `branch` that started at `ran_at`, on the set kept under
    `fingerprint`."""

    folder: Path
    ran_at: datetime
    branch: str
    fingerprint: str

    @property
    def when(self) -> str:
        """When the run started, as a person reads a time."""
        return when_said(self.ran_at)

    @property
    def _naming(self) -> Naming:
        """What names the run in its results file."""
        return Naming(self.branch, self.ran_at, self.fingerprint)

    def _kept(self, results: dict[str, object], summary: str) -> Report:
        """Writes `results` as the results file and `summary` beside it in the Report's folder, made if it isn't yet, and
        answers the finished run."""
        self.folder.mkdir(parents=True, exist_ok=True)
        results_file.write(self.folder, results)
        (self.folder / SUMMARY).write_text(summary)
        return Report(self.folder, summary)


def _named(ran_at: datetime, branch: str) -> str:
    """The name of a Report's folder, by when its run started and its branch."""
    return f"{ran_at:%Y-%m-%d-%H%M%S}-{branch.replace('/', '-')}"


@dataclass(frozen=True)
class FullRunReport(_ReportToKeep):
    """A full Bench run's Report, whose results file is read for main's newest result. Its folder is where its
    remake's GPUs' logs are kept too."""

    @classmethod
    def of(cls, runs: Path, ran_at: datetime, branch: str, fingerprint: str) -> Self:
        """The Report of the full run on `branch` that started at `ran_at` on the set kept under `fingerprint`, its
        folder in `runs` named by when it started and its branch."""
        return cls(runs / _named(ran_at, branch), ran_at, branch, fingerprint)

    def finished(self, found: FullRunFound, home_shelf_bytes: int, deleted: Sequence[WayOfHearing]) -> Report:
        """Keeps the run as it `found`: its results file as `results_file.full_run` lays it out, with how many bytes
        the Home shelf holds, `home_shelf_bytes`, and each way of hearing `deleted` from it; and its summary as
        `full_run_said` words it."""
        results = results_file.full_run(self._naming, found, home_shelf_bytes, deleted)
        return self._kept(results, full_run_said(self.when, found, home_shelf_bytes, deleted))


@dataclass(frozen=True)
class QuickLookReport(_ReportToKeep):
    """A Quick look's Report, whose results file only later Quick looks read for main's newest result."""

    @classmethod
    def of(cls, runs: Path, ran_at: datetime, branch: str, fingerprint: str) -> Self:
        """The Report of the Quick look on `branch` that started at `ran_at` on the set kept under `fingerprint`, its
        folder named by when it started and its branch in `runs`' `quick-looks` folder."""
        return cls(runs / QUICK_LOOKS / _named(ran_at, branch), ran_at, branch, fingerprint)

    def looked(self, found: QuickLookFound) -> Report:
        """Keeps the Quick look as it `found`: its results file as `results_file` lays it out, and its summary as
        `quick_look_said` words it."""
        return self._kept(
            results_file.quick_look(self._naming, found),
            quick_look_said(self.branch, self.when, found, self.folder),
        )
