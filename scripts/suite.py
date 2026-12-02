"""The suite: pytest's seams and then Vitest's, as one run against one Slow line (ADRs 39, 73).

`check_suite` fails when a test fails, or when a seam file is missing or holds no tests, and on success prints the
suite's time against its Slow line, its 5 slowest tests across both test runners, and every test's name grouped by the
program it enters and its feature (a Python test class, or a Vitest describe block).
"""

import json
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from seams import PHONE_PAGE_SEAM, PYTHON_SEAMS, ROOT
from timed_runs import Ran, RunFailed, Test, run_timed, run_until_hang_stop
from timings import SUITE_SLOW_LINE_SECONDS, Timed


def check_suite() -> int:
    return run_timed("suite", SUITE_SLOW_LINE_SECONDS, run_suite)


def run_suite(hang_stop: float) -> Ran:
    """Both test runners, one after the other, until the suite's one Hang stop."""
    with tempfile.TemporaryDirectory() as scratch:
        python, python_times = python_tests(Path(scratch), hang_stop)
        phone_page, phone_page_times = phone_page_tests(Path(scratch), hang_stop)
    tests = python + phone_page
    return Ran(tests, python_times + phone_page_times, "tests", f"What the product promises: {len(tests)} tests")


def python_tests(scratch: Path, hang_stop: float) -> tuple[list[Test], list[Timed]]:
    """The Python seams' tests and each test's time, from pytest's report."""
    report = scratch / "pytest.xml"
    # A seam file missing, or holding no tests, fails the run.
    run_seam_tests([sys.executable, "-m", "pytest", "-q", f"--junitxml={report}", *PYTHON_SEAMS], hang_stop)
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


def phone_page_tests(scratch: Path, hang_stop: float) -> tuple[list[Test], list[Timed]]:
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
        hang_stop,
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


def run_seam_tests(command: list[str], hang_stop: float) -> None:
    """Runs one test runner until the suite's Hang stop; RunFailed carries what it said on a failure, and Stuck what
    it said before being stopped."""
    run = run_until_hang_stop(command, hang_stop, dict(os.environ))
    if run.returncode != 0:
        raise RunFailed(run.stdout + run.stderr)


def readable_feature(test_class: str) -> str:
    """`TestStartingASession` reads as "Starting a session", and `TestGPURental` as "GPU rental"."""
    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*", test_class.removeprefix("Test"))
    later = [word if word.isupper() and len(word) > 1 else word.lower() for word in words[1:]]
    return " ".join(words[:1] + later) if words else test_class
