"""The suite's and the journeys' times against their Slow lines, and the store of saved timings (ADR 73).

A passing run of the suite or the journeys (scripts/timed_runs.py) is a TimedRun. `keep_timings` saves it, printing
nothing, in .check-timings.json, which git ignores, beside the other run's last one; an unreadable file is written
afresh. `saved_crossings` reads back the saved runs over their Slow line, for scripts/slow_line_issue.py, after a run on
GitHub, to tell the owner. Going over a line never fails a run; OVER_THE_LINE_ADVICE says who acts on it, and how.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

ROOT = Path(__file__).resolve().parent.parent

# The Slow lines: how long the whole suite, both test runners together, and the whole journeys run, building the page
# and starting the programs included, may take on the clock before a run warns that they have grown. A run over one
# passes; the owner decides whether to trim the tests or, deliberately and with a new ADR, raise the line. Set from
# three Full-check runs on GitHub, whose run a merge waits for: the slowest of the three plus 25%, rounded up to a whole
# minute (#159, ADR 73). The Mac uses the same lines.
# The suite took 141.4 s, 177.8 s and 175.8 s: 177.8 s × 1.25 = 222.3 s, so 4 minutes.
SUITE_SLOW_LINE_SECONDS = 4 * 60
# The journeys took 11.7 s, 13.3 s and 14.0 s: 14.0 s × 1.25 = 17.5 s, so 1 minute.
JOURNEYS_SLOW_LINE_SECONDS = 1 * 60
# How many of the slowest tests, or journeys, each run prints and saves.
SLOWEST_SHOWN = 5
# The suite's and the journeys' times in their last passing runs, kept for the Slow-line issue; the repository ignores
# it.
TIMINGS = ROOT / ".check-timings.json"
# Who acts on a run over its Slow line, and how, wherever such a run is told of (ADR 73).
OVER_THE_LINE_ADVICE = (
    "The owner decides, from the Slow-line issue, whether to trim the tests or deliberately raise the line, with the "
    "reason in a new ADR. An agent only reports the time, and never re-runs, edits or deletes a test for speed."
)

# Which run it is, by what it is saved as.
SavedAs = Literal["suite", "journeys"]
# What the suite's and the journeys' runs are called where their time is told, by what they are saved as.
SAVED_RUN_NAMES: dict[SavedAs, str] = {"suite": "The suite", "journeys": "The journeys"}


@dataclass(frozen=True)
class Timed:
    """One test, or one journey in one browser, by its full name, and how long it took."""

    name: str
    seconds: float


@dataclass(frozen=True)
class TimedRun:
    """A passing run of the suite or the journeys: which it is, by what it is saved as, its time, its Slow line, and its
    slowest tests or journeys."""

    saved_as: SavedAs
    seconds: float
    slow_line: int
    slowest: list[Timed]

    @property
    def run_label(self) -> str:
        """What the run is called where its time is told: "The suite" or "The journeys"."""
        return SAVED_RUN_NAMES[self.saved_as]

    def is_over(self) -> bool:
        """Whether it took longer than its Slow line."""
        return self.seconds > self.slow_line

    def time_against_line(self) -> str:
        """Reads as "The suite took 4 min 12 s; the Slow line is 4 min", then " (over by 12 s)" when it is over."""
        said = f"{self.run_label} took {as_duration(self.seconds)}; the Slow line is {as_duration(self.slow_line)}"
        return f"{said} (over by {as_duration(self.seconds - self.slow_line)})" if self.is_over() else said


def slowest_of(times: list[Timed]) -> list[Timed]:
    """The slowest few, slowest first."""
    return sorted(times, key=lambda timed: timed.seconds, reverse=True)[:SLOWEST_SHOWN]


def as_duration(seconds: float) -> str:
    """95.2 reads as "1 min 35 s", 7.04 as "7.0 s", and 0.042 as "0.04 s"."""
    if seconds < 1:
        return f"{seconds:.2f} s"
    if seconds < 60:
        return f"{seconds:.1f} s"
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} min {rest} s" if rest else f"{minutes} min"


def keep_timings(run: TimedRun) -> None:
    """Saves one passing run's time, the suite's or the journeys', beside the other's last one, printing nothing: its
    Slow line and its slowest tests. A run over its line is saved like any other, so what crossed it, and by how much,
    can be read here after the run."""
    saved = saved_timings()
    saved[run.saved_as] = {
        "taken": datetime.now().astimezone().isoformat(timespec="seconds"),
        "slow_line_seconds": run.slow_line,
        "seconds": round(run.seconds, 2),
        "slowest": [{"name": timed.name, "seconds": round(timed.seconds, 2)} for timed in run.slowest],
    }
    TIMINGS.write_text(json.dumps(saved, indent=2) + "\n")


def saved_timings() -> dict[str, Any]:
    """The last passing runs' timings, as `keep_timings` saved them under "suite" and "journeys", each with when it was
    taken, its Slow line, its time and its slowest tests; empty until a run has saved one. `saved_crossings` reads them
    for the Slow-line issue."""
    try:
        timings = json.loads(TIMINGS.read_text())
    # A file cut short or edited by hand counts as none saved: the timings are only for the Slow-line issue, and they
    # never change whether the checks pass (spec #135).
    except (FileNotFoundError, ValueError):
        return {}
    return timings if isinstance(timings, dict) else {}


def saved_crossings() -> list[TimedRun]:
    """The saved suite and journeys runs over their Slow line, the suite first; empty when neither is. On GitHub, each
    run starts with no timings saved, so these are that run's (scripts/slow_line_issue.py)."""
    timings = saved_timings()
    crossings = []
    for saved_as in SAVED_RUN_NAMES:
        saved = timings.get(saved_as)
        if saved is not None:
            slowest = [Timed(timed["name"], timed["seconds"]) for timed in saved["slowest"]]
            timed_run = TimedRun(saved_as, saved["seconds"], saved["slow_line_seconds"], slowest)
            if timed_run.is_over():
                crossings.append(timed_run)
    return crossings
