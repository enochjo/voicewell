"""The Tests' one timed run (scripts/test), on the clock (ADRs 150, 151).

`python scripts/check_runs.py suite` runs it, as scripts/test does: pytest's seams and then Vitest's. It fails when a
test fails, or when a seam file is missing or holds no tests. On success it prints its time against its Slow line, its
slowest tests, and every test's name grouped by the program it enters and its feature, and saves its time in
.check-timings.json, which git ignores. A run over the Slow line still passes, with a warning; only a run still going
at the Hang stop is stopped, and fails as stuck. Either way it prints what is wrong and exits 1, and changes no kept
file.

On the Mac, test runs take turns (scripts/taking_turns.py): the suite waits for any other run before its clock starts,
so the Slow line and the Hang stop time the tests, not the wait.

`python scripts/check_runs.py limits`, one of the Checks, fails when the Tests' guard on GitHub
(.github/workflows/tests.yml) could stop them before the suite reached its Hang stop, or when scripts/merge's
wait for a running check ends before that guard.

`saved_crossing` reads back the saved run when it was over the Slow line, for scripts/slow_line_issue.py, after a run
on GitHub, to tell the owner. Going over the line never fails a run; OVER_THE_LINE_ADVICE says who acts on it, and how.
"""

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

# How long the suite may take on the clock before it warns that it has grown; a run over it passes. The owner decides
# whether to trim the tests or, deliberately and with a new ADR, raise it. Set from three runs of the Tests on GitHub,
# whose run a merge waits for: the slowest of the three plus 25%, rounded up to a whole minute (#159, ADR 151). The Mac
# uses the same line. The suite took 141.4 s, 177.8 s and 175.8 s: 177.8 s × 1.25 = 222.3 s, so 4 minutes.
SLOW_LINE_SECONDS = 4 * 60
# A run still going this long is stuck rather than slow, and is stopped and fails. An unmeasured starting value (ADR
# 101), well above any run seen so far (ADR 151).
HANG_STOP_SECONDS = 10 * 60
# A run stopped at its Hang stop is stopped as Ctrl-C would stop it, and forced this much later: stopping the programs
# takes seconds, so half a minute more means the test runner itself is stuck.
STOP_GRACE_SECONDS = 30
# What the Tests spend on GitHub besides running the tests: installing (PR #163).
SETUP_SECONDS_ON_GITHUB = 3 * 60
# How many of the slowest tests a run prints and saves.
SLOWEST_SHOWN = 5
# The suite's time in its last passing run, kept for the Slow-line issue; the repository ignores it.
TIMINGS = ROOT / ".check-timings.json"
# Who acts on a run over the Slow line, and how, wherever such a run is told of (ADR 151).
OVER_THE_LINE_ADVICE = (
    "The owner decides, from the Slow-line issue, whether to trim the tests or deliberately raise the line, with the "
    "reason in a new ADR. An agent only reports the time, and never re-runs, edits or deletes a test for speed."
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
    """A passing run of the suite: its time, the Slow line it ran against, and its slowest tests."""

    seconds: float
    slow_line: int
    slowest: list[Timed]

    def is_over(self) -> bool:
        """Whether it took longer than its Slow line."""
        return self.seconds > self.slow_line

    def time_against_line(self) -> str:
        """Reads as "The suite took 4 min 12 s; the Slow line is 4 min", then " (over by 12 s)" when it is over."""
        said = f"The suite took {as_duration(self.seconds)}; the Slow line is {as_duration(self.slow_line)}"
        return f"{said} (over by {as_duration(self.seconds - self.slow_line)})" if self.is_over() else said


def run_and_time() -> int:
    """Runs the suite on the clock, with one Slow line and one Hang stop for the whole run, and prints what it says; on
    success it saves its time. 0 when its tests pass, 1 when they fail or it is stuck. On the Mac it first waits its
    turn, and holds it for both test runners; the clock starts once it has its turn, so waiting is never timed."""
    with taking_turns():
        started = time.monotonic()  # noqa: TID251 - Outside systems are ports, handed in: the tooling isn't Voicewell and no startup hands it the clock, so it times real runs by the machine's
        try:
            with tempfile.TemporaryDirectory() as scratch:
                tests, times = run_suite(Path(scratch), started + HANG_STOP_SECONDS)
        except Stuck as stuck:
            print(stuck)
            print(
                f"The suite: still running at {as_duration(HANG_STOP_SECONDS)}, the Hang stop, so stopped. It looks "
                "stuck, not slow. What it said up to then is above."
            )
            return 1
        except RunFailed as failure:
            print(failure)
            return 1
        slowest = sorted(times, key=lambda timed: timed.seconds, reverse=True)[:SLOWEST_SHOWN]
        timed_run = TimedRun(time.monotonic() - started, SLOW_LINE_SECONDS, slowest)  # noqa: TID251 - Outside systems are ports, handed in: the tooling isn't Voicewell and no startup hands it the clock, so it times real runs by the machine's
        keep_timing(timed_run)
        print(f"{timed_run.time_against_line()}.")
        if timed_run.is_over():
            print(f"⚠️ This is a warning, not a failure: the run passes. {OVER_THE_LINE_ADVICE}")
        print(f"The {len(slowest)} slowest tests:")
        for timed in slowest:
            print(f"  {as_duration(timed.seconds)}  {timed.name}")
        print(f"\nWhat the product promises: {len(tests)} tests")
        print_test_names(tests)
        return 0


def run_until_hang_stop(command: list[str], hang_stop_at: float) -> subprocess.CompletedProcess[str]:
    """Runs one test runner until it ends or the clock reaches the Hang stop. There it is stopped as Ctrl-C would stop
    it, so it stops what it started and says which tests were still running, and forced if it is stuck in stopping
    too; Stuck carries what it said."""
    with subprocess.Popen(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=max(hang_stop_at - time.monotonic(), 0))  # noqa: TID251 - Outside systems are ports, handed in: the tooling isn't Voicewell and no startup hands it the clock, so it times real runs by the machine's
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGINT)
            try:
                stdout, stderr = process.communicate(timeout=STOP_GRACE_SECONDS)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                stdout, stderr = process.communicate()
            raise Stuck(stdout + stderr) from None
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def run_suite(scratch: Path, hang_stop_at: float) -> tuple[list[Test], list[Timed]]:
    """Both test runners, pytest's seams and then Vitest's, one after the other, until the suite's one Hang stop: every
    test, and each one's time. RunFailed when its tests fail, and Stuck from run_until_hang_stop."""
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
        # pytest names a test's place "tests.test_front_desk.TestRefunds": its folder, file and class.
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
    """The page seams' tests, the Phone page's and Watching's, and each one's time."""
    report = scratch / "vitest.json"
    # vitest.config.ts points Vitest at the seam file, as the shape check holds it to; a seam file missing, or holding no
    # tests, fails the run. The default reporter says what failed; the JSON one, written to its file, gives the names.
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
            # A describe block is the feature, as a test class is in Python; Vitest's names are already sentences.
            test = Test(seam.title, " › ".join(result["ancestorTitles"]), result["title"])
            tests.append(test)
            times.append(Timed(full_name(test), (result.get("duration") or 0) / 1000))
    return tests, times


def run_seam_tests(command: list[str], hang_stop_at: float) -> None:
    """Runs one test runner until the suite's Hang stop; RunFailed carries what it said on a failure."""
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
    """Saves a passing run's time, its Slow line and its slowest tests, printing nothing. A run over its line is saved
    like any other, so whether it crossed it, and by how much, can be read here after the run."""
    saved = {
        "taken": datetime.now().astimezone().isoformat(timespec="seconds"),  # noqa: TID251 - Outside systems are ports, handed in: the tooling isn't Voicewell and no startup hands it the clock, so it times real runs by the machine's
        "slow_line_seconds": run.slow_line,
        "seconds": round(run.seconds, 2),
        "slowest": [{"name": timed.name, "seconds": round(timed.seconds, 2)} for timed in run.slowest],
    }
    TIMINGS.write_text(json.dumps(saved, indent=2) + "\n")


def saved_crossing() -> TimedRun | None:
    """The saved run when it was over its Slow line; None when it wasn't, or no run has saved one. On GitHub, each run
    starts with no time saved, so this is that run's (scripts/slow_line_issue.py)."""
    try:
        saved = json.loads(TIMINGS.read_text())
        timed_run = TimedRun(
            saved["seconds"],
            saved["slow_line_seconds"],
            [Timed(timed["name"], timed["seconds"]) for timed in saved["slowest"]],
        )
    # A file cut short, edited by hand or saved in an older shape counts as none saved: the time is only for the
    # Slow-line issue, and it never changes whether the checks pass (spec #135).
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        return None
    return timed_run if timed_run.is_over() else None


def limit_breaches() -> list[str]:
    """Where the Tests' guard on GitHub, or scripts/merge's wait for a running check, is written shorter than
    the suite's Hang stop allows for. Both are read from their own files, where their own reasons are given."""
    workflow = (ROOT / ".github/workflows/tests.yml").read_text()
    guard_minutes = int(must_find(r"^\s*timeout-minutes:\s*(\d+)\s*$", workflow, "tests.yml's timeout-minutes"))
    merge_wait = int(must_find(r"\brun_wait=(\d+)\b", (ROOT / "scripts/merge").read_text(), "scripts/merge's run_wait"))
    # The suite stopped at its Hang stop, and forced at the end of its grace, after the setup.
    longest = SETUP_SECONDS_ON_GITHUB + HANG_STOP_SECONDS + STOP_GRACE_SECONDS
    breaches = []
    if guard_minutes * 60 < longest:
        breaches.append(
            f".github/workflows/tests.yml's timeout-minutes of {guard_minutes} could stop the Tests "
            f"before a stuck run reaches its Hang stop: the setup and the suite's Hang stop and grace take up to "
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
        case ["suite"]:
            sys.exit(run_and_time())
        case _:
            sys.exit("Usage: check_runs.py suite|limits")
