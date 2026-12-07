"""The one owner of where things sit in a Bench run's Report folder."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from voicewell.bench.stage4_report import results_file
from voicewell.bench.checkout import CheckedOut
from voicewell.bench.stage3_bench_run import Found
from voicewell.bench.stage4_report.summary import said, when_said
from voicewell.hearing.candidates import Candidate

# A run's summary, in its folder beside its results file.
SUMMARY = "summary.md"


def folder_named(folder: Path, started: datetime, branch: str) -> Path:
    return folder / f"{started:%Y-%m-%d-%H%M%S}-{branch.replace('/', '-')}"


@dataclass(frozen=True)
class Report:
    folder: Path
    summary: str


@dataclass(frozen=True)
class ReportToKeep:
    folder: Path
    ran_at: datetime
    checked_out: CheckedOut
    fingerprint: str
    candidate: Candidate

    @property
    def when(self) -> str:
        """When the run started, as a person reads a time."""
        return when_said(self.ran_at)

    def finished(self, found: Found, ended_at: datetime, home_shelf_bytes: int) -> Report:
        took = ended_at - self.ran_at
        summary = said(self.checked_out.branch, self.when, found, home_shelf_bytes, self.folder, took, self.candidate)
        self.folder.mkdir(parents=True, exist_ok=True)
        results_file.write(self.folder, self.ran_at, took, self.checked_out, self.fingerprint, found, home_shelf_bytes)
        (self.folder / SUMMARY).write_text(summary)
        return Report(self.folder, summary)
