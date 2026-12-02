"""The check runs, each defined once: the suite and the Phone page's journeys, on the clock (ADRs 39, 52, 73).

`python scripts/check_runs.py <name>` runs one, as scripts/check does, by the name CHECK_RUNS gives it: `suite` runs
pytest's seams and then Vitest's, and `journeys` the Phone page's journey tests in Safari's engine and Android's Chrome.
A run fails when a test fails, or when a seam file is missing or holds no tests. On success it prints its time against
its Slow line, its slowest tests or journeys, and every test's name grouped by the program it enters and its feature,
and saves its time in .check-timings.json, which git ignores, beside the other runs' last ones. A run over its Slow line
still passes, with a warning; only a run still going at its Hang stop is stopped, and fails as stuck. Either way it
prints what is wrong and exits 1, and changes no kept file.

`python scripts/check_runs.py limits`, one of the Fast checks, fails when the Full checks' guard on GitHub
(.github/workflows/full-checks.yml) could stop them before every run reached its Hang stop, or when scripts/merge's
wait for a running check ends before that guard.

`saved_crossings` reads back the saved runs over their Slow line, for scripts/slow_line_issue.py, after a run on GitHub,
to tell the owner. Going over a line never fails a run; OVER_THE_LINE_ADVICE says who acts on it, and how.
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
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from project_settings import JOURNEYS, PHONE_PAGE_SEAM, PYTHON_SEAMS, ROOT

# A run stopped at its Hang stop is stopped as Ctrl-C would stop it, and forced this much later: stopping the programs
# takes seconds, so half a minute more means the test runner itself is stuck.
STOP_GRACE_SECONDS = 30
# What the Full checks spend on GitHub besides the check runs: installing, and the other checks (PR #163).
SETUP_SECONDS_ON_GITHUB = 3 * 60
# How many of the slowest tests, or journeys, each run prints and saves.
SLOWEST_SHOWN = 5
# The check runs' times in their last passing runs, kept for the Slow-line issue; the repository ignores it.
TIMINGS = ROOT / ".check-timings.json"
# Who acts on a run over its Slow line, and how, wherever such a run is told of (ADR 73).
OVER_THE_LINE_ADVICE = (
    "The owner decides, from the Slow-line issue, whether to trim the tests or deliberately raise the line, with the "
    "reason in a new ADR. An agent only reports the time, and never re-runs, edits or deletes a test for speed."
)


@dataclass(frozen=True)
class Test:
    """One test, or one journey, as its name is printed: under the program it enters, and its feature."""

    program: str
    # The feature the test sits under, its class or describe block; empty when it sits under none.
    feature: str
    name: str


@dataclass(frozen=True)
class Timed:
    """One test, or one journey in one browser, by its full name, and how long it took."""

    name: str
    seconds: float


@dataclass(frozen=True)
class Ran:
    """What a passing run's tests were: each test, each one's time, and the line that heads the list of their names."""

    tests: list[Test]
    times: list[Timed]
    headline: str


class RunFailed(Exception):
    """A test runner's tests failed; the message is what it said, and any advice on fixing it."""


class Stuck(Exception):
    """A test runner was still going at the Hang stop and was stopped; the message is what it had said."""


@dataclass(frozen=True)
class CheckRun:
    """One check run: what it is called, its two time limits, and how it starts and its report is read."""

    # What scripts/check runs it by, and what its time is saved under.
    name: str
    # What it is called where its time is told, such as "The suite".
    called: str
    # How long the whole run may take on the clock before it warns that it has grown; a run over it passes. The owner
    # decides whether to trim the tests or, deliberately and with a new ADR, raise it. Set from three Full-check runs on
    # GitHub, whose run a merge waits for: the slowest of the three plus 25%, rounded up to a whole minute (#159, ADR
    # 73). The Mac uses the same lines.
    slow_line_seconds: int
    # A run still going this long is stuck rather than slow, and is stopped and fails.
    hang_stop_seconds: int
    # Reads after "The 5 slowest ", such as "tests".
    slowest_are: str
    # Starts its test runners in a scratch folder until the moment, on the monotonic clock, of its Hang stop, and reads
    # their reports; RunFailed when its tests fail, and Stuck from run_until_hang_stop.
    run: Callable[[Path, float], Ran]


@dataclass(frozen=True)
class TimedRun:
    """A passing check run: the name it is saved under, what it is called where its time is told, its time, its Slow
    line, and its slowest tests or journeys."""

    name: str
    called: str
    seconds: float
    slow_line: int
    slowest: list[Timed]

    def is_over(self) -> bool:
        """Whether it took longer than its Slow line."""
        return self.seconds > self.slow_line

    def time_against_line(self) -> str:
        """Reads as "The suite took 4 min 12 s; the Slow line is 4 min", then " (over by 12 s)" when it is over."""
        said = f"{self.called} took {as_duration(self.seconds)}; the Slow line is {as_duration(self.slow_line)}"
        return f"{said} (over by {as_duration(self.seconds - self.slow_line)})" if self.is_over() else said


def run_and_time(check_run: CheckRun) -> int:
    """Runs one check run on the clock, with one Slow line and one Hang stop for the whole run, and prints what it
    says; on success it saves its time. 0 when its tests pass, 1 when they fail or it is stuck."""
    started = time.monotonic()
    try:
        with tempfile.TemporaryDirectory() as scratch:
            ran = check_run.run(Path(scratch), started + check_run.hang_stop_seconds)
    except Stuck as stuck:
        print(stuck)
        print(
            f"{check_run.called}: still running at {as_duration(check_run.hang_stop_seconds)}, the Hang stop, so "
            "stopped. It looks stuck, not slow. What it said up to then is above."
        )
        return 1
    except RunFailed as failure:
        print(failure)
        return 1
    slowest = sorted(ran.times, key=lambda timed: timed.seconds, reverse=True)[:SLOWEST_SHOWN]
    timed_run = TimedRun(
        check_run.name, check_run.called, time.monotonic() - started, check_run.slow_line_seconds, slowest
    )
    keep_timings(timed_run)
    print(f"{timed_run.time_against_line()}.")
    if timed_run.is_over():
        print(f"⚠️ This is a warning, not a failure: the run passes. {OVER_THE_LINE_ADVICE}")
    print(f"The {len(slowest)} slowest {check_run.slowest_are}:")
    for timed in slowest:
        print(f"  {as_duration(timed.seconds)}  {timed.name}")
    print(f"\n{ran.headline}")
    print_test_names(ran.tests)
    return 0


def run_until_hang_stop(
    command: list[str], hang_stop_at: float, environment: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    """Runs one test runner until it ends or the clock reaches the Hang stop. There it is stopped as Ctrl-C would stop
    it, so it stops what it started and says which tests were still running, and forced if it is stuck in stopping
    too; Stuck carries what it said."""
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
            stdout, stderr = process.communicate(timeout=max(hang_stop_at - time.monotonic(), 0))
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGINT)
            try:
                stdout, stderr = process.communicate(timeout=STOP_GRACE_SECONDS)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                stdout, stderr = process.communicate()
            raise Stuck(stdout + stderr) from None
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def run_suite(scratch: Path, hang_stop_at: float) -> Ran:
    """Both test runners, pytest's seams and then Vitest's, one after the other, until the suite's one Hang stop."""
    python, python_times = python_tests(scratch, hang_stop_at)
    phone_page, phone_page_times = phone_page_tests(scratch, hang_stop_at)
    tests = python + phone_page
    return Ran(tests, python_times + phone_page_times, f"What the product promises: {len(tests)} tests")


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


def phone_page_tests(scratch: Path, hang_stop_at: float) -> tuple[list[Test], list[Timed]]:
    """The Phone page's tests, and each one's time."""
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
        for result in file["assertionResults"]:
            # A describe block is the feature, as a test class is in Python; Vitest's names are already sentences.
            test = Test(PHONE_PAGE_SEAM.title, " › ".join(result["ancestorTitles"]), result["title"])
            tests.append(test)
            times.append(Timed(full_name(test), (result.get("duration") or 0) / 1000))
    return tests, times


def run_seam_tests(command: list[str], hang_stop_at: float) -> None:
    """Runs one test runner until the suite's Hang stop; RunFailed carries what it said on a failure."""
    run = run_until_hang_stop(command, hang_stop_at, dict(os.environ))
    if run.returncode != 0:
        raise RunFailed(run.stdout + run.stderr)


def readable_feature(test_class: str) -> str:
    """`TestStartingASession` reads as "Starting a session", and `TestGPURental` as "GPU rental"."""
    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*", test_class.removeprefix("Test"))
    later = [word if word.isupper() and len(word) > 1 else word.lower() for word in words[1:]]
    return " ".join(words[:1] + later) if words else test_class


def run_journeys(scratch: Path, hang_stop_at: float) -> Ran:
    """The journeys, each in both browsers; building the page and starting the programs are part of the run, so of its
    time."""
    report = scratch / "playwright.json"
    # playwright.config.ts starts the programs and names the browsers. The line reporter says which journey failed, in
    # which browser and at which step; the JSON one, written to its file, gives the names.
    command = [str(ROOT / "node_modules/.bin/playwright"), "test", "--reporter=line,json"]
    environment = os.environ | {"PLAYWRIGHT_JSON_OUTPUT_FILE": str(report)}
    print(f"Every step's screenshot, in both browsers, and the screen a journey failed at: {JOURNEYS.screenshots}/")
    run = run_until_hang_stop(command, hang_stop_at, environment)
    said = run.stdout + run.stderr
    if run.returncode != 0:
        # Playwright's own advice for these two points away from this repository's way of fixing them.
        if "Executable doesn't exist" in said:
            said += "\nThe browser engines aren't installed at the version Playwright pins: run scripts/set-up."
        if "is already used" in said:
            said += "\nSomething already holds the Front desk's port, perhaps scripts/run-on-the-mac: stop it first."
        raise RunFailed(said)
    journeys, times = journey_tests(json.loads(report.read_text()))
    return Ran(
        journeys,
        times,
        f"What a person can do, start to finish: {len(journeys)}, each in Safari's engine and Android's Chrome",
    )


def journey_tests(report: Any) -> tuple[list[Test], list[Timed]]:
    """Each journey once, from Playwright's JSON report, though it ran in both browsers, and each journey's time in each
    browser; a describe block, if any, is its feature, as in the seams' list."""
    journeys: list[Test] = []
    times: list[Timed] = []

    def gather(suite: Any, features: list[str]) -> None:
        for spec in suite["specs"]:
            journey = Test(JOURNEYS.title, " › ".join(features), spec["title"])
            if journey not in journeys:
                journeys.append(journey)
            for run in spec["tests"]:
                # A journey retried in a browser took all its tries.
                milliseconds = sum(result["duration"] for result in run["results"])
                name = " › ".join([*features, spec["title"]])
                times.append(Timed(f"{name} ({run['projectName']})", milliseconds / 1000))
        # Playwright leaves out an empty list of inner describe blocks.
        for inner in suite.get("suites", []):
            gather(inner, [*features, inner["title"]])

    for file in report["suites"]:
        gather(file, [])
    return journeys, times


# Every check run, in the order scripts/check runs them. Each Hang stop is an unmeasured starting value (ADR 61), well
# above any run seen so far (ADR 73).
CHECK_RUNS = {
    check_run.name: check_run
    for check_run in (
        # The suite took 141.4 s, 177.8 s and 175.8 s: 177.8 s × 1.25 = 222.3 s, so 4 minutes.
        CheckRun("suite", "The suite", 4 * 60, 10 * 60, "tests", run_suite),
        # The journeys took 11.7 s, 13.3 s and 14.0 s: 14.0 s × 1.25 = 17.5 s, so 1 minute.
        CheckRun("journeys", "The journeys", 1 * 60, 10 * 60, "journeys, each in one browser", run_journeys),
    )
}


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


def keep_timings(run: TimedRun) -> None:
    """Saves one passing run's time under its name, beside the other runs' last ones, printing nothing: its Slow line
    and its slowest tests. A run over its line is saved like any other, so what crossed it, and by how much, can be
    read here after the run."""
    saved = saved_timings()
    saved[run.name] = {
        "taken": datetime.now().astimezone().isoformat(timespec="seconds"),
        "slow_line_seconds": run.slow_line,
        "seconds": round(run.seconds, 2),
        "slowest": [{"name": timed.name, "seconds": round(timed.seconds, 2)} for timed in run.slowest],
    }
    TIMINGS.write_text(json.dumps(saved, indent=2) + "\n")


def saved_timings() -> dict[str, Any]:
    """The last passing runs' timings, as `keep_timings` saved them under each run's name; empty until a run has saved
    one."""
    try:
        timings = json.loads(TIMINGS.read_text())
    # A file cut short or edited by hand counts as none saved: the timings are only for the Slow-line issue, and they
    # never change whether the checks pass (spec #135).
    except (FileNotFoundError, ValueError):
        return {}
    return timings if isinstance(timings, dict) else {}


def saved_crossings() -> list[TimedRun]:
    """The saved check runs over their Slow line, in CHECK_RUNS's order; empty when none is. On GitHub, each run starts
    with no timings saved, so these are that run's (scripts/slow_line_issue.py)."""
    timings = saved_timings()
    crossings = []
    for check_run in CHECK_RUNS.values():
        saved = timings.get(check_run.name)
        if saved is not None:
            slowest = [Timed(timed["name"], timed["seconds"]) for timed in saved["slowest"]]
            timed_run = TimedRun(
                check_run.name, check_run.called, saved["seconds"], saved["slow_line_seconds"], slowest
            )
            if timed_run.is_over():
                crossings.append(timed_run)
    return crossings


def limit_breaches() -> list[str]:
    """Where the Full checks' guard on GitHub, or scripts/merge's wait for a running check, is written shorter than
    the check runs' Hang stops allow for. Both are read from their own files, where their own reasons are given."""
    workflow = (ROOT / ".github/workflows/full-checks.yml").read_text()
    guard_minutes = int(must_find(r"^\s*timeout-minutes:\s*(\d+)\s*$", workflow, "full-checks.yml's timeout-minutes"))
    merge_wait = int(must_find(r"\brun_wait=(\d+)\b", (ROOT / "scripts/merge").read_text(), "scripts/merge's run_wait"))
    # Every check run stopped at its Hang stop, and forced at the end of its grace, after the setup.
    longest = SETUP_SECONDS_ON_GITHUB + sum(
        check_run.hang_stop_seconds + STOP_GRACE_SECONDS for check_run in CHECK_RUNS.values()
    )
    breaches = []
    if guard_minutes * 60 < longest:
        breaches.append(
            f".github/workflows/full-checks.yml's timeout-minutes of {guard_minutes} could stop the Full checks "
            f"before a stuck run reaches its Hang stop: the setup and every check run's Hang stop and grace take up to "
            f"{as_duration(longest)} (scripts/check_runs.py)"
        )
    if merge_wait < guard_minutes * 60:
        breaches.append(
            f"scripts/merge's run_wait of {as_duration(merge_wait)} ends before the Full checks' guard of "
            f"{guard_minutes} min (.github/workflows/full-checks.yml), so it could refuse a run that is still allowed"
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
        case [name] if name in CHECK_RUNS:
            sys.exit(run_and_time(CHECK_RUNS[name]))
        case _:
            sys.exit(f"Usage: check_runs.py {'|'.join(CHECK_RUNS)}|limits")
