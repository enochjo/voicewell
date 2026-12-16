"""`tests` runs the Tests on the clock: it fails when a test fails, a seam holds no tests, or the run hits its Hang
stop; a run over the Time budget passes with a warning. On the Mac it first waits its turn, untimed. `limits`, one of
the Static checks, fails when GitHub's guard or scripts/merge's wait could end before the Hang stop. `saved_crossing`
reads back the last saved run if it crossed the Time budget."""

import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from project_settings import PYTHON_SEAMS, ROOT, VITEST_SEAMS
from taking_turns import taking_turns

# The Time budget, in seconds: the owner's limit of 30 s for the Tests on the Mac, doubled because GitHub's machines run
# them slower. Raised only by the owner, with a new ADR.
TIME_BUDGET_SECONDS = 60
# A run still going this long is stuck, not slow. Guessed, well above any run seen so far.
HANG_STOP_SECONDS = 10 * 60
# Stopping a test runner takes seconds, so one still going half a minute after Ctrl-C is stuck in stopping too.
STOP_GRACE_SECONDS = 30
# What the Tests spend on GitHub besides running the tests: installing (PR #163).
SETUP_SECONDS_ON_GITHUB = 3 * 60
SLOWEST_SHOWN = 5
# The Tests' time in their last passing run, kept for the Time-budget issue.
TIMINGS = ROOT / ".check-timings.json"
OVER_THE_BUDGET_ADVICE = (
    "The owner decides, from the Time-budget issue, whether to trim the tests or deliberately raise the budget, with "
    "the reason in a new ADR. An agent only reports the time, and never re-runs, edits or deletes a test for speed."
)


@dataclass(frozen=True)
class Test:
    """One test, as its name is printed: under the program it enters, and its feature."""

    program: str
    # The feature the test sits under, its class or describe block; empty when it sits under none.
    feature: str
    name: str


@dataclass(frozen=True)
class Timed:
    """One test, by its full name, and how long it took."""

    name: str
    seconds: float


class RunFailed(Exception):
    """A test runner's tests failed; the message is what it said, and any advice on fixing it."""


class Stuck(Exception):
    """A test runner was still going at the Hang stop and was stopped; the message is what it had said."""


@dataclass(frozen=True)
class TimedRun:
    """A passing run of the Tests: its time, the Time budget it ran against, and its slowest tests."""

    seconds: float
    time_budget: int
    slowest: list[Timed]

    def is_over(self) -> bool:
        """Whether it took longer than its Time budget."""
        return self.seconds > self.time_budget

    def time_against_budget(self) -> str:
        """Reads as "The Tests took 4 min 12 s; the Time budget is 4 min", then " (over by 12 s)" when it is over."""
        said = f"The Tests took {as_duration(self.seconds)}; the Time budget is {as_duration(self.time_budget)}"
        return f"{said} (over by {as_duration(self.seconds - self.time_budget)})" if self.is_over() else said


def run_and_time() -> int:
    """Runs and prints the Tests, saving its time when it passes: 0 when its tests pass, 1 when they fail or it is
    stuck. On the Mac it waits its turn first, untimed."""
    with taking_turns():
        started = time.monotonic()  # noqa: TID251 - the tooling isn't Voicewell, so it times real runs by the machine's clock
        try:
            with tempfile.TemporaryDirectory() as scratch:
                tests, times = run_tests(Path(scratch), started + HANG_STOP_SECONDS)
        except Stuck as stuck:
            print(stuck)
            print(
                f"The Tests: still running at {as_duration(HANG_STOP_SECONDS)}, the Hang stop, so stopped. It looks "
                "stuck, not slow. What it said up to then is above."
            )
            return 1
        except RunFailed as failure:
            print(failure)
            return 1
        slowest = sorted(times, key=lambda timed: timed.seconds, reverse=True)[:SLOWEST_SHOWN]
        timed_run = TimedRun(time.monotonic() - started, TIME_BUDGET_SECONDS, slowest)  # noqa: TID251 - the tooling isn't Voicewell, so it times real runs by the machine's clock
        keep_timing(timed_run)
        print(f"{timed_run.time_against_budget()}.")
        if timed_run.is_over():
            print(f"⚠️ This is a warning, not a failure: the run passes. {OVER_THE_BUDGET_ADVICE}")
        print(f"The {len(slowest)} slowest tests:")
        for timed in slowest:
            print(f"  {as_duration(timed.seconds)}  {timed.name}")
        print(f"\nWhat the product promises: {len(tests)} tests")
        print_test_names(tests)
        return 0


def run_until_hang_stop(command: list[str], hang_stop_at: float) -> subprocess.CompletedProcess[str]:
    """Runs one test runner until it ends or the Hang stop. Stopped there as by Ctrl-C, it says which tests were
    still running; Stuck carries what it said."""
    with subprocess.Popen(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=max(hang_stop_at - time.monotonic(), 0))  # noqa: TID251 - the tooling isn't Voicewell, so it times real runs by the machine's clock
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGINT)
            try:
                stdout, stderr = process.communicate(timeout=STOP_GRACE_SECONDS)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                stdout, stderr = process.communicate()
            raise Stuck(stdout + stderr) from None
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def run_tests(scratch: Path, hang_stop_at: float) -> tuple[list[Test], list[Timed]]:
    """Every test of both test runners, and each one's time, within one Hang stop. RunFailed when a test fails, Stuck at
    the Hang stop."""
    python, python_times = python_tests(scratch, hang_stop_at)
    pages, page_times = page_tests(scratch, hang_stop_at)
    return python + pages, python_times + page_times


def python_tests(scratch: Path, hang_stop_at: float) -> tuple[list[Test], list[Timed]]:
    """The Python seams' tests and each test's time, from pytest's report."""
    report = scratch / "pytest.xml"
    # A seam file missing, or holding no tests, fails the run.
    run_seam_tests([sys.executable, "-m", "pytest", "-q", f"--junitxml={report}", *PYTHON_SEAMS], hang_stop_at)
    tests = []
    times = []
    for case in ElementTree.parse(report).getroot().iter("testcase"):
        folder, file, *test_class = case.attrib["classname"].split(".")
        seam = f"{folder}/{file}.py"
        took = float(case.attrib["time"])
        test = Test(
            PYTHON_SEAMS[seam].title,
            readable_feature("".join(test_class)),
            case.attrib["name"].removeprefix("test_").replace("_", " "),
        )
        tests.append(test)
        times.append(Timed(full_name(test), took))
    return tests, times


def full_name(test: Test) -> str:
    """A test's program, feature and name, as the slowest tests are listed."""
    return " › ".join(part for part in (test.program, test.feature, test.name) if part)


def page_tests(scratch: Path, hang_stop_at: float) -> tuple[list[Test], list[Timed]]:
    """The page seam's tests, the Phone page's, and each one's time."""
    report = scratch / "vitest.json"
    # The default reporter says what failed; the JSON one gives the names.
    run_seam_tests(
        [
            str(ROOT / "node_modules/.bin/vitest"),
            "run",
            "--reporter=default",
            "--reporter=json",
            f"--outputFile.json={report}",
        ],
        hang_stop_at,
    )
    tests = []
    times = []
    for file in json.loads(report.read_text())["testResults"]:
        seam = VITEST_SEAMS[Path(file["name"]).relative_to(ROOT).as_posix()]
        for result in file["assertionResults"]:
            # A describe block is the feature, as a test class is in Python.
            test = Test(seam.title, " › ".join(result["ancestorTitles"]), result["title"])
            tests.append(test)
            times.append(Timed(full_name(test), (result.get("duration") or 0) / 1000))
    return tests, times


def run_seam_tests(command: list[str], hang_stop_at: float) -> None:
    """Runs one test runner until the Tests' Hang stop; RunFailed carries what it said on a failure."""
    run = run_until_hang_stop(command, hang_stop_at)
    if run.returncode != 0:
        raise RunFailed(run.stdout + run.stderr)


def readable_feature(test_class: str) -> str:
    """`TestStartingASession` reads as "Starting a session", and `TestGPURental` as "GPU rental"."""
    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*", test_class.removeprefix("Test"))
    later = [word if word.isupper() and len(word) > 1 else word.lower() for word in words[1:]]
    return " ".join(words[:1] + later) if words else test_class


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


def as_duration(seconds: float) -> str:
    """95.2 reads as "1 min 35 s", 7.04 as "7.0 s", and 0.042 as "0.04 s"."""
    if seconds < 1:
        return f"{seconds:.2f} s"
    if seconds < 60:
        return f"{seconds:.1f} s"
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} min {rest} s" if rest else f"{minutes} min"


def keep_timing(run: TimedRun) -> None:
    """Saves a passing run's time, its Time budget and its slowest tests, printing nothing."""
    saved = {
        "taken": datetime.now().astimezone().isoformat(timespec="seconds"),  # noqa: TID251 - the tooling isn't Voicewell, so it times real runs by the machine's clock
        "time_budget_seconds": run.time_budget,
        "seconds": round(run.seconds, 2),
        "slowest": [{"name": timed.name, "seconds": round(timed.seconds, 2)} for timed in run.slowest],
    }
    TIMINGS.write_text(json.dumps(saved, indent=2) + "\n")


def saved_crossing() -> TimedRun | None:
    """The saved run when it was over its Time budget; None when it wasn't, or no readable run is saved."""
    try:
        saved = json.loads(TIMINGS.read_text())
        timed_run = TimedRun(
            saved["seconds"],
            saved["time_budget_seconds"],
            [Timed(timed["name"], timed["seconds"]) for timed in saved["slowest"]],
        )
    # The time is only for the Time-budget issue and never decides whether the checks pass, so a bad file is none.
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        return None
    return timed_run if timed_run.is_over() else None


def limit_breaches() -> list[str]:
    """Each place where GitHub's guard on the Tests, or scripts/merge's wait for a running check, could end before a
    stuck run of the Tests reaches its Hang stop."""
    workflow = (ROOT / ".github/workflows/tests.yml").read_text()
    guard_minutes = int(must_find(r"^\s*timeout-minutes:\s*(\d+)\s*$", workflow, "tests.yml's timeout-minutes"))
    merge_wait = int(must_find(r"\brun_wait=(\d+)\b", (ROOT / "scripts/merge").read_text(), "scripts/merge's run_wait"))
    longest = SETUP_SECONDS_ON_GITHUB + HANG_STOP_SECONDS + STOP_GRACE_SECONDS
    breaches = []
    if guard_minutes * 60 < longest:
        breaches.append(
            f".github/workflows/tests.yml's timeout-minutes of {guard_minutes} could stop the Tests "
            f"before a stuck run reaches its Hang stop: the setup and the Tests' Hang stop and grace take up to "
            f"{as_duration(longest)} (scripts/check_runs.py)"
        )
    if merge_wait < guard_minutes * 60:
        breaches.append(
            f"scripts/merge's run_wait of {as_duration(merge_wait)} ends before the Tests' guard of "
            f"{guard_minutes} min (.github/workflows/tests.yml), so it could refuse a run that is still allowed"
        )
    return breaches


def must_find(pattern: str, text: str, what: str) -> str:
    """The one value the pattern finds in the text; a value missing, or written twice, stops the check naming it."""
    found = re.findall(pattern, text, re.MULTILINE)
    if len(found) != 1:
        sys.exit(f"Can't read {what}: found {len(found)} values where one is written.")
    return str(found[0])


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["limits"]:
            breaches = limit_breaches()
            for breach in breaches:
                print(breach)
            sys.exit(1 if breaches else 0)
        case ["tests"]:
            sys.exit(run_and_time())
        case _:
            sys.exit("Usage: check_runs.py tests|limits")
