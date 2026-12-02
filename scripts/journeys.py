"""The Phone page's journeys, in Safari's engine and Android's Chrome, as one run against their own Slow line (ADRs 52,
73).

`check_journeys` fails when a journey fails, and on success prints their time against their Slow line, the 5 slowest
journeys, each in one browser, each journey's name once, and where its screenshots are.
"""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from seams import JOURNEYS, ROOT
from timed_runs import Ran, RunFailed, Test, run_timed, run_until_hang_stop
from timings import JOURNEYS_SLOW_LINE_SECONDS, Timed


def check_journeys() -> int:
    # Building the page and starting the programs are part of the journeys' run, so of their time.
    return run_timed("journeys", JOURNEYS_SLOW_LINE_SECONDS, run_journeys)


def run_journeys(hang_stop: float) -> Ran:
    with tempfile.TemporaryDirectory() as scratch:
        report = Path(scratch) / "playwright.json"
        # playwright.config.ts starts the programs and names the browsers. The line reporter says which journey
        # failed, in which browser and at which step; the JSON one, written to its file, gives the names.
        command = [str(ROOT / "node_modules/.bin/playwright"), "test", "--reporter=line,json"]
        environment = os.environ | {"PLAYWRIGHT_JSON_OUTPUT_FILE": str(report)}
        print(f"Every step's screenshot, in both browsers, and the screen a journey failed at: {JOURNEYS.screenshots}/")
        run = run_until_hang_stop(command, hang_stop, environment)
        said = run.stdout + run.stderr
        if run.returncode != 0:
            # Playwright's own advice for these two points away from this repository's way of fixing them.
            if "Executable doesn't exist" in said:
                said += "\nThe browser engines aren't installed at the version Playwright pins: run scripts/set-up."
            if "is already used" in said:
                said += (
                    "\nSomething already holds the Front desk's port, perhaps scripts/run-on-the-mac: stop it first."
                )
            raise RunFailed(said)
        journeys, times = journey_tests(json.loads(report.read_text()))
    return Ran(
        journeys,
        times,
        "journeys, each in one browser",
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
