"""The Report: the folder a Bench run leaves in the Mac's Bench folder's `runs`, a full run's or a Quick look's alike,
named by when it started and its branch, and the one owner of where things sit in it: a results file for agents, as
`voicewell.bench.results_file` lays it out, and a summary for the owner, as the summary's module words what the run
found. It hands out the folders of earlier runs' Reports, where main's newest result is looked for."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Self

from voicewell.bench import results_file
from voicewell.bench.findings import Found
from voicewell.bench.replaying import WayOfHearing
from voicewell.bench.results_file import Naming
from voicewell.bench.run_record import Clips
from voicewell.bench.summary import said, when_said

# A run's summary, in its folder beside its results file.
SUMMARY = "summary.md"


@dataclass(frozen=True)
class Report:
    """A finished Bench run's Report, as kept: its `folder`, holding its results file and summary, and the `summary`
    itself."""

    folder: Path
    summary: str


@dataclass(frozen=True)
class ReportToKeep:
    """A Report, kept in `folder` in the Mac's Bench folder's `runs`: of the run on `branch` that started at `ran_at`,
    choosing `clips` of the set kept under `fingerprint`. Its folder is where its remake's GPUs' logs are kept too."""

    folder: Path
    ran_at: datetime
    branch: str
    fingerprint: str
    clips: Clips

    @classmethod
    def of(cls, runs: Path, ran_at: datetime, branch: str, fingerprint: str, clips: Clips) -> Self:
        """The Report of the run on `branch` that started at `ran_at`, choosing `clips` of the set kept under
        `fingerprint`, its folder in `runs` named by when it started and its branch."""
        return cls(runs / f"{ran_at:%Y-%m-%d-%H%M%S}-{branch.replace('/', '-')}", ran_at, branch, fingerprint, clips)

    @property
    def when(self) -> str:
        """When the run started, as a person reads a time."""
        return when_said(self.ran_at)

    def earlier(self) -> list[Path]:
        """The folder of every earlier run's Report in `runs`, newest first; none on the Mac's first run, which finds
        no `runs` yet."""
        runs = self.folder.parent
        folders = [inside for inside in runs.iterdir() if inside.is_dir()] if runs.is_dir() else []
        # A folder's name starts with when its run started.
        return sorted(folders, key=lambda folder: folder.name, reverse=True)

    def finished(self, found: Found, home_shelf_bytes: int, deleted: Sequence[WayOfHearing]) -> Report:
        """Keeps the run as it `found`: its results file as `results_file` lays it out, with how many bytes the Home
        shelf holds, `home_shelf_bytes`, and each way of hearing `deleted` from it; and its summary as `said` words
        it, in the Report's folder, made if it isn't yet."""
        naming = Naming(self.branch, self.ran_at, self.fingerprint, self.clips)
        summary = said(self.when, found, home_shelf_bytes, deleted, self.folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        results_file.write(self.folder, results_file.results(naming, found, home_shelf_bytes, deleted))
        (self.folder / SUMMARY).write_text(summary)
        return Report(self.folder, summary)
