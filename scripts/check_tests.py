"""Holds the tests to their shape and size (ADRs 39, 70; CODING_STANDARDS.md, Tests). Run by scripts/check.

`shape` fails when a test, or anything kept for tests such as a fake or fixture, sits anywhere but the four
seam files or the Phone page's journey-test folder, or when a seam test imports past its seam's interface.
`suite` runs the whole suite, pytest's seams and then Vitest's, fails when a test fails, and on success prints its time
against its Slow line, its 5 slowest tests across both test runners, and every test's name grouped by the program it
enters and its feature (a Python test class, or a Vitest describe block).
`journeys` runs the Phone page's journey tests in Safari's engine and Android's Chrome, fails when a journey fails, and
on success prints their time against their own Slow line, the 5 slowest journeys, each in one browser, each journey's
name once and where its screenshots are.
A run over its Slow line still passes, with a warning; only a run still going at its Hang stop is stopped, and fails as
stuck (ADR 73).
Each prints what is wrong and exits 1 on a breach; none changes any kept file.
After a passing run, `suite` and `journeys` each also save how long each seam's tests, or the journeys, took, against
their Slow line, with their slowest tests, in .check-timings.json, which git ignores, for the Module map
(scripts/module-map) to read, and, after a run on GitHub, for scripts/slow_line_issue.py to tell the owner of a run over
its line. Saving them prints nothing, and an unreadable file is written afresh.
"""

import ast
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
# The Hang stop, for the suite and for the journeys each: a run still going this long is stuck rather than slow, and is
# stopped and fails. An unmeasured starting value (ADR 61), well above any run seen so far (ADR 73).
HANG_STOP_SECONDS = 10 * 60
# How many of the slowest tests, or journeys, each run prints and saves.
SLOWEST_SHOWN = 5
# Each seam's time, and the journeys', in the last passing run, kept for the Module map and the Slow-line issue; the
# repository ignores it.
TIMINGS = ROOT / ".check-timings.json"
# Who acts on a run over its Slow line, and how, wherever such a run is told of (ADR 73).
OVER_THE_LINE_ADVICE = (
    "The owner decides, from the Slow-line issue, whether to trim the tests or deliberately raise the line, with the "
    "reason in a new ADR. An agent only reports the time, and never re-runs, edits or deletes a test for speed."
)
# What the suite's and the journeys' runs are called where their time is told, by what they are saved as.
SAVED_RUN_NAMES: dict[Literal["suite", "journeys"], str] = {"suite": "The suite", "journeys": "The journeys"}


@dataclass(frozen=True)
class PythonSeam:
    title: str
    # What a test of this seam may import from voicewell: the program's startup, and the interfaces of the
    # modules that offer the fakes and definitions it enters with (ADR 39, 42). Nothing deeper.
    interface: frozenset[str]


# The Module map reads PYTHON_SEAMS (each title as its PythonSeam's first argument), PHONE_PAGE_SEAM, PHONE_PAGE_TITLE,
# JOURNEY_FOLDER and JOURNEYS_TITLE from this file's source by name, at every merge, so renaming one means updating
# scripts/module_map.py too.
PYTHON_SEAMS = {
    "tests/test_front_desk.py": PythonSeam(
        "The Front desk",
        frozenset({"voicewell.startups.front_desk", "voicewell.renting", "voicewell.clock", "voicewell.phone_link"}),
    ),
    "tests/test_session.py": PythonSeam(
        "A session",
        frozenset(
            {
                "voicewell.startups.session_gpu",
                "voicewell.session_app",
                "voicewell.hearing",
                "voicewell.hearing.listener.fake",
                "voicewell.transcript",
                "voicewell.renting",
                "voicewell.clock",
                "voicewell.phone_link",
                "voicewell.phone_link.stand_in_phone",
            }
        ),
    ),
    # The Listener's fake, for the GPUs the Bench rents (ADR 70), is offered by its own module, so no side a Bench run
    # plays loads it (ADR 72).
    "tests/test_bench.py": PythonSeam(
        "The Bench",
        frozenset(
            {
                "voicewell.bench",
                "voicewell.renting",
                "voicewell.clock",
                "voicewell.hearing",
                "voicewell.hearing.listener.fake",
            }
        ),
    ),
}
PHONE_PAGE_SEAM = "tests/phone_page.test.ts"
PHONE_PAGE_TITLE = "The Phone page"
# The Phone page's seam test reaches the page only through its pure piece, imported by this path,
# and imports nothing else but its test library.
PHONE_PAGE_INTERFACE = "phone_page/src/pure_piece"
PHONE_PAGE_LIBRARIES = {"vitest"}
JOURNEY_FOLDER = "tests/phone_page_journeys/"
JOURNEYS_TITLE = "The Phone page's journeys"
# Where playwright.config.ts keeps every step's screenshot, its outputDir; the repository ignores it.
JOURNEY_SCREENSHOTS = "journey-screenshots/"

TEST_FOLDERS = {"tests", "test", "__tests__"}
TEST_FILE_NAME = re.compile(r"^(test_.*\.py|.*_test\.py|conftest\.py|.*\.(test|spec)\.[cm]?[jt]sx?)$")
SCRIPT_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs"}
TEST_LIBRARY_IMPORT = re.compile(r"""(from|import|require\()\s*['"](vitest|@playwright/test)['"]""")
SCRIPT_IMPORT = re.compile(r"""(?:from|import|import\(|require\()\s*['"]([^'"]+)['"]""")


def project_files() -> list[str]:
    """Every file in the repository that git would keep: committed, staged or new, but not ignored."""
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [path for path in listed.splitlines() if (ROOT / path).is_file()]


def is_allowed_place(path: str) -> bool:
    return path in PYTHON_SEAMS or path == PHONE_PAGE_SEAM or path.startswith(JOURNEY_FOLDER)


def looks_like_a_test(path: str) -> bool:
    """A test file by its name or folder, or a file that uses a test library."""
    file = Path(path)
    if TEST_FILE_NAME.match(file.name) or TEST_FOLDERS.intersection(file.parts[:-1]):
        return True
    if file.suffix == ".py":
        # pytest runs only the seam files, so a test function elsewhere never runs; using pytest is what shows one.
        tree = ast.parse((ROOT / file).read_text(), filename=path)
        return any(
            isinstance(node, ast.Import | ast.ImportFrom) and "pytest" in imported_modules(node)
            for node in ast.walk(tree)
        )
    # A tool's config file, such as vitest.config.ts, names its test library without being a test.
    if file.suffix in SCRIPT_SUFFIXES and ".config." not in file.name:
        return bool(TEST_LIBRARY_IMPORT.search((ROOT / file).read_text()))
    return False


def imported_modules(node: ast.Import | ast.ImportFrom) -> list[str]:
    """Each module an import statement reaches: `from a import b` reaches a, and a.b too when b is a module."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    module = node.module or ""
    submodules = [f"{module}.{alias.name}" for alias in node.names if is_module(f"{module}.{alias.name}")]
    return submodules or [module]


def is_module(dotted: str) -> bool:
    if not dotted.startswith("voicewell"):
        return False
    path = ROOT / "src" / Path(*dotted.split("."))
    # Named exactly, since the Mac's disk would also find scenarios.py for SCENARIOS.
    return path.parent.is_dir() and bool({path.name, f"{path.name}.py"} & {one.name for one in path.parent.iterdir()})


def python_seam_breaches(path: str, seam: PythonSeam) -> list[str]:
    tree = ast.parse((ROOT / path).read_text(), filename=path)
    breaches = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        reached = ["(a relative import)"] if isinstance(node, ast.ImportFrom) and node.level else imported_modules(node)
        for module in reached:
            if module.split(".")[0] in ("voicewell", "(a relative import)") and module not in seam.interface:
                breaches.append(
                    f"{path}:{node.lineno} imports {module}, past its seam; "
                    f"its seam test imports only {', '.join(sorted(seam.interface))}"
                )
    return breaches


def phone_page_seam_breaches() -> list[str]:
    breaches = []
    text = (ROOT / PHONE_PAGE_SEAM).read_text()
    for match in SCRIPT_IMPORT.finditer(text):
        target = match.group(1)
        if target in PHONE_PAGE_LIBRARIES:
            continue
        reached = (ROOT / PHONE_PAGE_SEAM).parent.joinpath(target).resolve()
        if re.sub(r"\.[cm]?[jt]sx?$", "", reached.as_posix()) != (ROOT / PHONE_PAGE_INTERFACE).as_posix():
            line = text.count("\n", 0, match.start()) + 1
            breaches.append(
                f"{PHONE_PAGE_SEAM}:{line} imports {target}, past its seam; "
                f"the Phone page's test imports only {PHONE_PAGE_INTERFACE}"
            )
    return breaches


def check_shape() -> int:
    files = project_files()
    breaches = [
        f"{path} is a test, or kept for tests, outside the four seam files and {JOURNEY_FOLDER}"
        for path in files
        if not is_allowed_place(path) and looks_like_a_test(path)
    ]
    for path, seam in PYTHON_SEAMS.items():
        if path in files:
            breaches += python_seam_breaches(path, seam)
    if PHONE_PAGE_SEAM in files:
        breaches += phone_page_seam_breaches()
    for breach in breaches:
        print(breach)
    if breaches:
        print("Tests live only in the seam files and reach a program only through its seam (CODING_STANDARDS.md).")
    return 1 if breaches else 0


@dataclass(frozen=True)
class Test:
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
class TimedRun:
    """A passing run of the suite or the journeys: which it is, by what it is saved as, its time, its Slow line, and its
    slowest tests or journeys."""

    saved_as: Literal["suite", "journeys"]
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


class SuiteFailed(Exception):
    """A seam's tests failed; the message is what its test runner said."""


class Stuck(Exception):
    """A test runner was still going at the Hang stop and was stopped; the message is what it had said."""


def check_suite() -> int:
    # One Slow line and one Hang stop for the whole suite, both test runners together, on the clock (ADR 73).
    started = time.monotonic()
    hang_stop = started + HANG_STOP_SECONDS
    try:
        with tempfile.TemporaryDirectory() as scratch:
            python, seams, python_times = python_tests(Path(scratch), hang_stop)
            phone_page_started = time.monotonic()
            phone_page, phone_page_times = phone_page_tests(Path(scratch), hang_stop)
    except Stuck as stuck:
        print(stuck)
        print(looks_stuck(SAVED_RUN_NAMES["suite"]))
        return 1
    except SuiteFailed as failure:
        print(failure)
        return 1
    ended = time.monotonic()
    if (ROOT / PHONE_PAGE_SEAM).is_file():
        # The only seam Vitest runs, so its whole run, starting Vitest included, is the Phone page's.
        seams[PHONE_PAGE_SEAM] = ended - phone_page_started
    tests = python + phone_page
    timed_run = TimedRun("suite", ended - started, SUITE_SLOW_LINE_SECONDS, slowest_of(python_times + phone_page_times))
    keep_timings(timed_run, seams)
    print_time(timed_run, "tests")
    print(f"\nWhat the product promises: {len(tests)} tests")
    print_test_names(tests)
    return 0


def slowest_of(times: list[Timed]) -> list[Timed]:
    """The slowest few, slowest first."""
    return sorted(times, key=lambda timed: timed.seconds, reverse=True)[:SLOWEST_SHOWN]


def print_time(run: TimedRun, slowest_are: str) -> None:
    """A passing run's time against its Slow line, a warning when it is over, and its slowest tests or journeys."""
    print(f"{run.time_against_line()}.")
    if run.is_over():
        print(f"⚠️ This is a warning, not a failure: the run passes. {OVER_THE_LINE_ADVICE}")
    print(f"The {len(run.slowest)} slowest {slowest_are}:")
    for timed in run.slowest:
        print(f"  {as_duration(timed.seconds)}  {timed.name}")


def looks_stuck(run_label: str) -> str:
    """What a run stopped at its Hang stop says, after what its test runner said."""
    return (
        f"{run_label}: still running at {as_duration(HANG_STOP_SECONDS)}, the Hang stop, so stopped. It looks stuck, "
        "not slow. What it said up to then is above."
    )


def as_duration(seconds: float) -> str:
    """95.2 reads as "1 min 35 s", 7.04 as "7.0 s", and 0.042 as "0.04 s"."""
    if seconds < 1:
        return f"{seconds:.2f} s"
    if seconds < 60:
        return f"{seconds:.1f} s"
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} min {rest} s" if rest else f"{minutes} min"


def keep_timings(run: TimedRun, places: dict[str, float]) -> None:
    """Saves one passing run's time, the suite's or the journeys', beside the other's last one, printing nothing: its
    Slow line, the time of each place its tests enter, by the seam file or the journey tests' folder the shape check
    names, the rest of the run, the test runners starting and loading the code, and its slowest tests. A run over its
    line is saved like any other, so what crossed it, and by how much, can be read here after the run."""
    saved = saved_timings()
    saved[run.saved_as] = {
        "taken": datetime.now().astimezone().isoformat(timespec="seconds"),
        "slow_line_seconds": run.slow_line,
        "seconds": round(run.seconds, 2),
        "places": {place: round(spent, 2) for place, spent in places.items()},
        "rest_seconds": round(run.seconds - sum(places.values()), 2),
        "slowest": [{"name": timed.name, "seconds": round(timed.seconds, 2)} for timed in run.slowest],
    }
    TIMINGS.write_text(json.dumps(saved, indent=2) + "\n")


def saved_timings() -> dict[str, Any]:
    """The last passing runs' timings, as `keep_timings` saved them under "suite" and "journeys", each with when it was
    taken, its Slow line, its time, each place's time, the rest and its slowest tests; empty until a run has saved one.
    The Module map reads them here, and `saved_crossings` for the Slow-line issue."""
    try:
        timings = json.loads(TIMINGS.read_text())
    # A file cut short or edited by hand counts as none saved: the timings are only for the Module map and the
    # Slow-line issue, and they never change whether the checks pass (spec #135).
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


def check_journeys() -> int:
    with tempfile.TemporaryDirectory() as scratch:
        report = Path(scratch) / "playwright.json"
        # playwright.config.ts starts the programs and names the browsers. The line reporter says which journey
        # failed, in which browser and at which step; the JSON one, written to its file, gives the names.
        command = [str(ROOT / "node_modules/.bin/playwright"), "test", "--reporter=line,json"]
        environment = os.environ | {"PLAYWRIGHT_JSON_OUTPUT_FILE": str(report)}
        started = time.monotonic()
        print(f"Every step's screenshot, in both browsers, and the screen a journey failed at: {JOURNEY_SCREENSHOTS}")
        try:
            run = run_until_hang_stop(command, started + HANG_STOP_SECONDS, environment)
        except Stuck as stuck:
            print(stuck)
            print(looks_stuck(SAVED_RUN_NAMES["journeys"]))
            return 1
        seconds = time.monotonic() - started
        said = run.stdout + run.stderr
        if run.returncode != 0:
            print(said)
            # Playwright's own advice for these two points away from this repository's way of fixing them.
            if "Executable doesn't exist" in said:
                print("The browser engines aren't installed at the version Playwright pins: run scripts/set-up.")
            if "is already used" in said:
                print("Something already holds the Front desk's port, perhaps scripts/run-on-the-mac: stop it first.")
            return 1
        journeys, times = journey_tests(json.loads(report.read_text()))
    # Building the page and starting the programs are part of the journeys' run, so of their time.
    timed_run = TimedRun("journeys", seconds, JOURNEYS_SLOW_LINE_SECONDS, slowest_of(times))
    keep_timings(timed_run, {JOURNEY_FOLDER: seconds})
    print_time(timed_run, "journeys, each in one browser")
    print(f"\nWhat a person can do, start to finish: {len(journeys)}, each in Safari's engine and Android's Chrome")
    print_test_names(journeys)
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


def journey_tests(report: Any) -> tuple[list[Test], list[Timed]]:
    """Each journey once, from Playwright's JSON report, though it ran in both browsers, and each journey's time in each
    browser; a describe block, if any, is its feature, as in the seams' list."""
    journeys: list[Test] = []
    times: list[Timed] = []

    def gather(suite: Any, features: list[str]) -> None:
        for spec in suite["specs"]:
            journey = Test(JOURNEYS_TITLE, " › ".join(features), spec["title"])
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


def python_tests(scratch: Path, hang_stop: float) -> tuple[list[Test], dict[str, float], list[Timed]]:
    """The Python seams' tests, each seam's time, its tests' own from pytest's report without pytest starting, and each
    test's time."""
    seams = [path for path in PYTHON_SEAMS if (ROOT / path).is_file()]
    if not seams:
        return [], {}, []
    report = scratch / "pytest.xml"
    # pytest's exit code 5 means a seam file holds no tests yet.
    run_seam_tests([sys.executable, "-m", "pytest", "-q", f"--junitxml={report}", *seams], hang_stop, passing={0, 5})
    tests = []
    times = []
    seconds = dict.fromkeys(seams, 0.0)
    for case in ElementTree.parse(report).getroot().iter("testcase"):
        # pytest names a test's place "tests.test_front_desk.TestRefunds": its folder, file and class.
        folder, file, *test_class = case.attrib["classname"].split(".")
        seam = f"{folder}/{file}.py"
        took = float(case.attrib["time"])
        seconds[seam] += took
        test = Test(
            PYTHON_SEAMS[seam].title,
            readable_feature("".join(test_class)),
            case.attrib["name"].removeprefix("test_").replace("_", " "),
        )
        tests.append(test)
        times.append(Timed(full_name(test), took))
    return tests, seconds, times


def full_name(test: Test) -> str:
    """A test's program, feature and name, as the slowest tests are listed."""
    return " › ".join(part for part in (test.program, test.feature, test.name) if part)


def phone_page_tests(scratch: Path, hang_stop: float) -> tuple[list[Test], list[Timed]]:
    """The Phone page's tests, and each one's time."""
    if not (ROOT / PHONE_PAGE_SEAM).is_file():
        return [], []
    report = scratch / "vitest.json"
    # vitest.config.ts points Vitest at the seam file.
    # The default reporter says what failed; the JSON one, written to its file, gives the names.
    # --passWithNoTests, as pytest's exit code 5: the seam file may hold no tests yet.
    run_seam_tests(
        [
            str(ROOT / "node_modules/.bin/vitest"),
            "run",
            "--passWithNoTests",
            "--reporter=default",
            "--reporter=json",
            f"--outputFile.json={report}",
        ],
        hang_stop,
        passing={0},
    )
    tests = []
    times = []
    for file in json.loads(report.read_text())["testResults"]:
        for result in file["assertionResults"]:
            # A describe block is the feature, as a test class is in Python; Vitest's names are already sentences.
            test = Test(PHONE_PAGE_TITLE, " › ".join(result["ancestorTitles"]), result["title"])
            tests.append(test)
            times.append(Timed(full_name(test), (result.get("duration") or 0) / 1000))
    return tests, times


def run_seam_tests(command: list[str], hang_stop: float, passing: set[int]) -> None:
    """Runs one test runner until the suite's Hang stop; SuiteFailed carries what it said on a failure, and Stuck what
    it said before being stopped."""
    run = run_until_hang_stop(command, hang_stop, dict(os.environ))
    if run.returncode not in passing:
        raise SuiteFailed(run.stdout + run.stderr)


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


def readable_feature(test_class: str) -> str:
    """`TestStartingASession` reads as "Starting a session", and `TestGPURental` as "GPU rental"."""
    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*", test_class.removeprefix("Test"))
    later = [word if word.isupper() and len(word) > 1 else word.lower() for word in words[1:]]
    return " ".join(words[:1] + later) if words else test_class


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["shape"]:
            sys.exit(check_shape())
        case ["suite"]:
            sys.exit(check_suite())
        case ["journeys"]:
            sys.exit(check_journeys())
        case _:
            sys.exit("Usage: check_tests.py shape|suite|journeys")
