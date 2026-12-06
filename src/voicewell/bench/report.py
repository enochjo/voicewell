"""The Report: the folder a Bench run leaves in the Mac's Bench folder's `runs`, a Quick look's,
named by when it started and its branch, and the one owner of where things sit in it: a results file for agents, as
`voicewell.bench.results_file` lays it out, and a summary for the owner, as the summary's module words what the run
found."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Self

from voicewell.bench import results_file
from voicewell.bench.checkout import CheckedOut
from voicewell.bench.replaying import Found
from voicewell.bench.results_file import Naming
from voicewell.bench.run_record import Clips
from voicewell.bench.summary import said, when_said
from voicewell.hearing.candidates import Candidate

# A run's summary, in its folder beside its results file.
SUMMARY = "summary.md"


def folder_named(folder: Path, started: datetime, branch: str) -> Path:
    """The folder in `folder` of what a Bench command started at `started` on `branch` keeps, a run's Report or a
    remake's GPUs' logs, named by when it started and its branch."""
    return folder / f"{started:%Y-%m-%d-%H%M%S}-{branch.replace('/', '-')}"


@dataclass(frozen=True)
class Report:
    """A finished Bench run's Report, as kept: its `folder`, holding its results file and summary, and the `summary`
    itself."""

    folder: Path
    summary: str


@dataclass(frozen=True)
class ReportToKeep:
    """A Report, kept in `folder` in the Mac's Bench folder's `runs`: of the run of the checkout that held
    `checked_out`, which started at `ran_at`, choosing `clips` of the set kept under `fingerprint`, played from the
    Recorded hearings of `candidate`."""

    folder: Path
    ran_at: datetime
    checked_out: CheckedOut
    fingerprint: str
    clips: Clips
    candidate: Candidate

    @classmethod
    def of(
        cls, runs: Path, ran_at: datetime, checked_out: CheckedOut, fingerprint: str, clips: Clips, candidate: Candidate
    ) -> Self:
        """The Report of the run of the checkout that held `checked_out`, which started at `ran_at`, choosing `clips`
        of the set kept under `fingerprint`, played from `candidate`'s hearings, its folder in `runs` named by when it
        started and its branch."""
        return cls(folder_named(runs, ran_at, checked_out.branch), ran_at, checked_out, fingerprint, clips, candidate)

    @property
    def when(self) -> str:
        """When the run started, as a person reads a time."""
        return when_said(self.ran_at)

    def finished(self, found: Found, ended_at: datetime, home_shelf_bytes: int) -> Report:
        """Keeps the run, which ended at `ended_at`, as it `found`: its results file as `results_file` lays it out,
        with how many bytes the Home shelf holds, `home_shelf_bytes`; and its summary as `said` words it, in the
        Report's folder, made if it isn't yet."""
        took = ended_at - self.ran_at
        naming = Naming(self.ran_at, took, self.checked_out, self.fingerprint, self.clips)
        summary = said(self.checked_out.branch, self.when, found, home_shelf_bytes, self.folder, took, self.candidate)
        self.folder.mkdir(parents=True, exist_ok=True)
        results_file.write(self.folder, naming, found, home_shelf_bytes)
        (self.folder / SUMMARY).write_text(summary)
        return Report(self.folder, summary)
