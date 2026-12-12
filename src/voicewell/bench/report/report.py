"""The Report: the one owner of where a Bench run's Report sits in the Mac's Bench folder and of what its folder holds.
It keeps a finished run, and gives back the newest saved run of a language, which Watching shows."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from voicewell.bench.report import results_file, watching_file
from voicewell.bench.report.watching_file import Language, WatchedClip, WatchingFile
from voicewell.bench.checkout import CheckedOut
from voicewell.bench.scoring import Found
from voicewell.bench.mac import claimed_folder, when_said
from voicewell.bench.report.summary import summary_of
from voicewell.candidates import TODAY, Candidate

# Where in the Bench folder runs keep their Reports, each in a folder of its own; and what each folder holds.
RUNS = "runs"
RESULTS = "results.json"
SUMMARY = "summary.md"
WATCHING = "watching.json"


@dataclass(frozen=True)
class Report:
    """A kept run's Report: the folder it is kept in, and its summary as printed."""

    folder: Path
    summary: str


@dataclass(frozen=True)
class ReportToKeep:
    """The Report of a run that started at `ran_at`, to be kept in the Mac's `bench_folder` when it finishes."""

    bench_folder: Path
    ran_at: datetime
    checked_out: CheckedOut
    test_clip_set_fingerprint: str
    candidate: Candidate

    @property
    def when(self) -> str:
        """When the run started, as a person reads a time."""
        return when_said(self.ran_at)

    def finished(self, found: Found, ended_at: datetime, home_shelf_bytes: int, clips: Sequence[WatchedClip]) -> Report:
        """Keeps the run's results file, summary and Watching file, showing `clips`, in a new folder of its own, which
        no other run's files share, the run having found `found` and ended at `ended_at`, and returns its Report."""
        folder = claimed_folder(self.bench_folder / RUNS, self.ran_at, self.checked_out.branch)
        took = ended_at - self.ran_at
        summary = summary_of(self.checked_out.branch, self.when, found, home_shelf_bytes, folder, took, self.candidate)
        (folder / RESULTS).write_text(
            results_file.written(
                self.ran_at,
                took,
                self.checked_out,
                self.test_clip_set_fingerprint,
                found,
                home_shelf_bytes,
                self.candidate,
            )
        )
        watching = WatchingFile(
            self.when, self.checked_out.branch, found.reading.language, self.candidate.name, tuple(clips)
        )
        (folder / WATCHING).write_text(watching_file.written(watching))
        (folder / SUMMARY).write_text(summary)
        return Report(folder, summary)


def newest_run(bench_folder: Path, language: Language) -> WatchingFile | None:
    """The newest run kept in the Mac's `bench_folder` in `language` by today's candidate build, the last kept if two
    started in one second, or None if there is none. A run kept before the Watching file last changed isn't read."""
    for kept in sorted((bench_folder / RUNS).glob(f"*/{WATCHING}"), key=_started_then_kept, reverse=True):
        try:
            run = watching_file.read(kept.read_text())
        except ValueError:  # noqa: S112 - a run kept in an older Watching file layout is skipped by choice, not lost
            continue
        if run.language == language and run.candidate == TODAY.name:
            return run
    return None


def _started_then_kept(kept: Path) -> tuple[str, int]:
    """When the run whose Watching file is `kept` started, as its folder's name begins, then when the file was kept."""
    return kept.parent.name[: len("YYYY-MM-DD-HHMMSS")], kept.stat().st_mtime_ns
