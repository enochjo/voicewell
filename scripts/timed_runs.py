"""Runs the suite or the journeys on the clock, against its Slow line and the Hang stop (ADR 73).

`run_timed` takes which run it is, its Slow line and its runner. It fails when the runner says its tests failed; on
success it prints the run's time against its Slow line, its slowest tests or journeys, and every test's name grouped by
the program it enters and its feature, and saves the run's time (scripts/timings.py). A run over its Slow line still
passes, with a warning; only a run still going at its Hang stop is stopped, and fails as stuck.
"""

import os
import signal
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass

from seams import ROOT
from timings import (
    OVER_THE_LINE_ADVICE,
    SAVED_RUN_NAMES,
    SavedAs,
    Timed,
    TimedRun,
    as_duration,
    keep_timings,
    slowest_of,
)

# The Hang stop, for the suite and for the journeys each: a run still going this long is stuck rather than slow, and is
# stopped and fails. An unmeasured starting value (ADR 61), well above any run seen so far (ADR 73).
HANG_STOP_SECONDS = 10 * 60


@dataclass(frozen=True)
class Test:
    """One test, or one journey, as its name is printed: under the program it enters, and its feature."""

    program: str
    # The feature the test sits under, its class or describe block; empty when it sits under none.
    feature: str
    name: str


@dataclass(frozen=True)
class Ran:
    """What a passing runner hands back: its tests, each one's time, what its slowest are called, and the line that
    heads the list of its tests' names."""

    tests: list[Test]
    times: list[Timed]
    # Reads after "The 5 slowest ", such as "tests".
    slowest_are: str
    headline: str


class RunFailed(Exception):
    """A test runner's tests failed; the message is what it said, and any advice on fixing it."""


class Stuck(Exception):
    """A test runner was still going at the Hang stop and was stopped; the message is what it had said."""


def run_timed(saved_as: SavedAs, slow_line: int, runner: Callable[[float], Ran]) -> int:
    """Runs the suite or the journeys, handing the runner the clock's Hang stop, and prints what it says; 0 when its
    tests pass, 1 when they fail or it is stuck. One Slow line and one Hang stop for the whole run, on the clock."""
    started = time.monotonic()
    try:
        ran = runner(started + HANG_STOP_SECONDS)
    except Stuck as stuck:
        print(stuck)
        print(looks_stuck(saved_as))
        return 1
    except RunFailed as failure:
        print(failure)
        return 1
    timed_run = TimedRun(saved_as, time.monotonic() - started, slow_line, slowest_of(ran.times))
    keep_timings(timed_run)
    print_time(timed_run, ran.slowest_are)
    print(f"\n{ran.headline}")
    print_test_names(ran.tests)
    return 0


def run_until_hang_stop(
    command: list[str], hang_stop: float, environment: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    """Runs one test runner, the suite's or the journeys', until it ends or the clock reaches the Hang stop. There it is
    stopped as Ctrl-C would stop it, so it stops what it started and says which tests were still running, and forced
    if it is stuck in stopping too; Stuck carries what it said."""
    with subprocess.Popen(
        command,
        cwd=ROOT,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=max(hang_stop - time.monotonic(), 0))
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGINT)
            try:
                # Stopping the programs takes seconds; half a minute more means the test runner itself is stuck.
                stdout, stderr = process.communicate(timeout=30)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                stdout, stderr = process.communicate()
            raise Stuck(stdout + stderr) from None
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def print_time(run: TimedRun, slowest_are: str) -> None:
    """A passing run's time against its Slow line, a warning when it is over, and its slowest tests or journeys."""
    print(f"{run.time_against_line()}.")
    if run.is_over():
        print(f"⚠️ This is a warning, not a failure: the run passes. {OVER_THE_LINE_ADVICE}")
    print(f"The {len(run.slowest)} slowest {slowest_are}:")
    for timed in run.slowest:
        print(f"  {as_duration(timed.seconds)}  {timed.name}")


def looks_stuck(saved_as: SavedAs) -> str:
    """What a run stopped at its Hang stop says, after what its test runner said."""
    return (
        f"{SAVED_RUN_NAMES[saved_as]}: still running at {as_duration(HANG_STOP_SECONDS)}, the Hang stop, so stopped. "
        "It looks stuck, not slow. What it said up to then is above."
    )


def print_test_names(tests: list[Test]) -> None:
    """One line per test, its name read as a sentence, under its program and its feature."""
    by_program: dict[str, dict[str, list[str]]] = {}
    for test in tests:
        by_program.setdefault(test.program, {}).setdefault(test.feature, []).append(test.name)
    for program, features in by_program.items():
        print(f"\n{program}")
        for feature, names in features.items():
            indent = "  "
            if feature:
                print(f"  {feature}")
                indent = "    "
            for name in names:
                print(f"{indent}- {name}")
