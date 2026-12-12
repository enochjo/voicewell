"""The Report: the one owner of where a Bench run's Report sits in the Mac's Bench folder and of what its folder holds.
It keeps a finished run, and gives back the newest saved run of each language, which Watching shows."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from voicewell.bench.report import results_file, watching_file
from voicewell.bench.report.watching_file import WatchedClip, WatchingFile
from voicewell.bench.checkout import CheckedOut
from voicewell.bench.hearings import LANGUAGES, Language
from voicewell.bench.scoring import Found
from voicewell.bench.mac import folder_named, when_said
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
        """Keeps the run's results file, summary and Watching file, showing `clips`, in a folder of its own, the run
        having found `found` and ended at `ended_at`, and returns its Report."""
        folder = folder_named(self.bench_folder / RUNS, self.ran_at, self.checked_out.branch)
        took = ended_at - self.ran_at
        summary = summary_of(self.checked_out.branch, self.when, found, home_shelf_bytes, folder, took, self.candidate)
        folder.mkdir(parents=True, exist_ok=True)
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


def newest_runs(bench_folder: Path) -> Mapping[Language, WatchingFile | None]:
    """For every language, the newest run kept in the Mac's `bench_folder` in it by today's candidate build, or None if
    there is none. Runs are named by when they started, so the newest sorts last; a run kept before the Watching file,
    or before it last changed, isn't read."""
    newest: dict[Language, WatchingFile | None] = dict.fromkeys(LANGUAGES)
    for kept in sorted((bench_folder / RUNS).glob(f"*/{WATCHING}"), reverse=True):
        try:
            run = watching_file.read(kept.read_text())
        except ValueError:  # noqa: S112 - Define errors out of existence: a run kept in an older Watching file layout can't be compared, so it is skipped by choice, not lost
            continue
        if newest[run.language] is None and run.candidate == TODAY.name:
            newest[run.language] = run
            if None not in newest.values():
                break
    return newest
