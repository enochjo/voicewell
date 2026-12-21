"""`tests [seam file...]` runs the Tests, or only the named seams', on the clock, every seam even after one fails: it
fails when a test fails, a seam holds no tests, or the run hits its Hang stop, and says how long they took and whether
each seam passed, then any wait for the Mac's memory budget. `limits`, one of the Static checks, fails when GitHub's
guard or scripts/merge's wait could end before the Hang stop."""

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
from pathlib import Path

from project_settings import ROOT, SEAM_TEST
from memory_budget import a_run, started_as

# A run still going this long is stuck, not slow. Guessed, well above any run seen so far.
HANG_STOP_SECONDS = 10 * 60
# Stopping a test runner takes seconds, so one still going half a minute after Ctrl-C is stuck in stopping too.
STOP_GRACE_SECONDS = 30
# What the Tests spend on GitHub besides running the tests: installing (PR #163).
SETUP_SECONDS_ON_GITHUB = 3 * 60
SLOWEST_SHOWN = 5


@dataclass(frozen=True)
class Seam:
    """One program's seam, by its one test file from the repository's root."""

    path: str

    @property
    def is_python(self) -> bool:
        return self.path.endswith(".py")


def seams() -> list[Seam]:
    """Every seam, by the test files git would keep, the Python ones first."""
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    tests = [path for path in listed if SEAM_TEST.search(path) and (ROOT / path).is_file()]
    return [Seam(path) for path in sorted(tests, key=lambda path: (not path.endswith(".py"), path))]


@dataclass(frozen=True)
class Test:
    """One test, as its name is printed: under the program it enters, and its feature; and how long it took."""

    program: str
    # The feature the test sits under, its class or describe block; empty when it sits under none.
    feature: str
    name: str
    seconds: float


@dataclass(frozen=True)
class SeamRun:
    """One seam's run: its tests, each with its time in seconds, or, when they failed, what its test runner said."""

    seam: Seam
    tests: list[Test]
    failure: str | None


class Stuck(Exception):
    """A test runner was still going at the Hang stop and was stopped; the message is what it had said."""


def run_and_time(seams: list[Seam]) -> int:
    """Runs these seams' tests, each even after one fails, and prints how long they took and, last, whether each seam
    passed, then any wait for the memory budget: 0 when every seam passes, 1 when one fails or the run is stuck."""
    with a_run(started_as(), print):
        started = time.monotonic()
        try:
            with tempfile.TemporaryDirectory() as scratch:
                runs = [run_seam(seam, Path(scratch), started + HANG_STOP_SECONDS) for seam in seams]
        except Stuck as stuck:
            print(stuck)
            print(
                f"The Tests: still running at {as_duration(HANG_STOP_SECONDS)}, the Hang stop, so stopped. It looks "
                "stuck, not slow. What it said up to then is above."
            )
            return 1
        failed = [run for run in runs if run.failure is not None]
        for run in failed:
            print(run.failure)
        took = time.monotonic() - started
        print(f"The Tests took {as_duration(took)}.")
        if not failed:
            tests = [test for run in runs for test in run.tests]
            slowest = sorted(tests, key=lambda test: test.seconds, reverse=True)[:SLOWEST_SHOWN]
            print(f"The {len(slowest)} slowest tests:")
            for test in slowest:
                print(f"  {as_duration(test.seconds)}  {full_name(test)}")
            print(f"\nWhat the product promises: {len(tests)} tests")
            print_test_names(tests)
        print("\nEach seam:")
        for run in runs:
            print(f"  {'failed' if run.failure is not None else 'passed'}  {run.seam.path}")
        return 1 if failed else 0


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


def run_seam(seam: Seam, scratch: Path, hang_stop_at: float) -> SeamRun:
    """One seam's tests, run by its own test runner until the Tests' Hang stop; Stuck at the Hang stop. A seam file
    missing, or holding no tests, fails the seam."""
    report = scratch / f"{Path(seam.path).name}.report"
    if seam.is_python:
        command = [sys.executable, "-m", "pytest", "-q", f"--junitxml={report}", seam.path]
    else:
        # The default reporter says what failed; the JSON one gives the names.
        command = [
            str(ROOT / "node_modules/.bin/vitest"),
            "run",
            "--reporter=default",
            "--reporter=json",
            f"--outputFile.json={report}",
            seam.path,
        ]
    ran = run_until_hang_stop(command, hang_stop_at)
    if ran.returncode != 0:
        return SeamRun(seam, [], ran.stdout + ran.stderr)
    return SeamRun(seam, python_tests(seam, report) if seam.is_python else page_tests(seam, report), None)


def python_tests(seam: Seam, report: Path) -> list[Test]:
    """A Python seam's tests and each one's time, from pytest's report."""
    tests = []
    for case in ElementTree.parse(report).getroot().iter("testcase"):
        # The class name pytest reports is the test file's dotted path, then its class, if any.
        test_class = case.attrib["classname"].split(".")[len(Path(seam.path).with_suffix("").parts) :]
        tests.append(
            Test(
                seam.path,
                readable_feature("".join(test_class)),
                case.attrib["name"].removeprefix("test_").replace("_", " "),
                float(case.attrib["time"]),
            )
        )
    return tests


def full_name(test: Test) -> str:
    """A test's program, feature and name, as the slowest tests are listed."""
    return " › ".join(part for part in (test.program, test.feature, test.name) if part)


def page_tests(seam: Seam, report: Path) -> list[Test]:
    """A page seam's tests and each one's time, from Vitest's report."""
    tests = []
    for file in json.loads(report.read_text())["testResults"]:
        for result in file["assertionResults"]:
            # A describe block is the feature, as a test class is in Python.
            feature = " › ".join(result["ancestorTitles"])
            tests.append(Test(seam.path, feature, result["title"], (result.get("duration") or 0) / 1000))
    return tests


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
            sys.exit(run_and_time(seams()))
        case ["tests", *paths]:
            by_path = {seam.path: seam for seam in seams()}
            for path in paths:
                if path not in by_path:
                    print(f"{path} is no test seam. The seams are:", *by_path, sep="\n  ", file=sys.stderr)
                    sys.exit(2)
            sys.exit(run_and_time([by_path[path] for path in paths]))
        case _:
            sys.exit("Usage: check_runs.py tests [seam file...] | limits")
