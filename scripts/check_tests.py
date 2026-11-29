"""Holds the tests to their shape and size (ADRs 39, 70; CODING_STANDARDS.md, Tests). Run by scripts/check.

`shape` fails when a test, or anything kept for tests such as a fake or fixture, sits anywhere but the four
seam files or the Phone page's journey-test folder, or when a seam test imports past its seam's interface.
`suite` runs the whole suite, pytest's seams and then Vitest's, fails when a test fails or the two together take
more than two minutes, and on success prints every test's name grouped by the program it enters and its feature
(a Python test class, or a Vitest describe block).
`journeys` runs the Phone page's journey tests in Safari's engine and Android's Chrome, fails when a journey fails or
they take more than their own two minutes, and on success prints each journey's name once and where its screenshots
are.
Each prints what is wrong and exits 1 on a breach; none changes any kept file.
After a passing run, `suite` and `journeys` each also save how long each seam's tests, or the journeys, took, against
their budget, in .check-timings.json, which git ignores, for the Module map (scripts/module-map) to read. Saving them
prints nothing, and an unreadable file is written afresh.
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

# The two-minute budget is the decision, not a tuning (ADR 39).
BUDGET_SECONDS = 120
# The journeys' own limit, for all of them in both browsers together, building the page and starting the programs
# included. Decided for the same reason as the budget, outside it, and never raised either (spec #34).
JOURNEYS_LIMIT_SECONDS = 120
# Each seam's time, and the journeys', in the last passing run, kept for the Module map; the repository ignores it.
TIMINGS = ROOT / ".check-timings.json"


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


class SuiteFailed(Exception):
    """A seam's tests failed; the message is what its test runner said."""


def check_suite() -> int:
    # One budget for the whole suite, both test runners together (ADR 39).
    started = time.monotonic()
    deadline = started + BUDGET_SECONDS
    try:
        with tempfile.TemporaryDirectory() as scratch:
            python, seams = python_tests(Path(scratch), deadline)
            phone_page_started = time.monotonic()
            tests = python + phone_page_tests(Path(scratch), deadline)
    except subprocess.TimeoutExpired:
        print(
            f"The suite took more than {BUDGET_SECONDS // 60} minutes. Prune it; the budget is never raised (ADR 39)."
        )
        return 1
    except SuiteFailed as failure:
        print(failure)
        return 1
    ended = time.monotonic()
    if (ROOT / PHONE_PAGE_SEAM).is_file():
        # The only seam Vitest runs, so its whole run, starting Vitest included, is the Phone page's.
        seams[PHONE_PAGE_SEAM] = ended - phone_page_started
    keep_timings("suite", BUDGET_SECONDS, ended - started, seams)
    print(f"What the product promises: {len(tests)} tests")
    print_test_names(tests)
    return 0


def keep_timings(saved_as: Literal["suite", "journeys"], budget: int, seconds: float, places: dict[str, float]) -> None:
    """Saves one passing run's time, the suite's or the journeys', beside the other's last one, printing nothing: the
    time of each place its tests enter, by the seam file or the journey tests' folder the shape check names, and the
    rest of the run, the test runners starting and loading the code."""
    saved = saved_timings()
    saved[saved_as] = {
        "taken": datetime.now().astimezone().isoformat(timespec="seconds"),
        "budget_seconds": budget,
        "seconds": round(seconds, 2),
        "places": {place: round(spent, 2) for place, spent in places.items()},
        "rest_seconds": round(seconds - sum(places.values()), 2),
    }
    TIMINGS.write_text(json.dumps(saved, indent=2) + "\n")


def saved_timings() -> dict[str, Any]:
    """The last passing runs' timings, as `keep_timings` saved them under "suite" and "journeys", each with when it was
    taken, its budget, its time, each place's time and the rest; empty until a run has saved one. The Module map reads
    them here."""
    try:
        timings = json.loads(TIMINGS.read_text())
    # A file cut short or edited by hand counts as none saved: the timings are only for the Module map, and they never
    # change whether the checks pass (spec #135).
    except (FileNotFoundError, ValueError):
        return {}
    return timings if isinstance(timings, dict) else {}


def check_journeys() -> int:
    with tempfile.TemporaryDirectory() as scratch:
        report = Path(scratch) / "playwright.json"
        # playwright.config.ts starts the programs and names the browsers. The line reporter says which journey
        # failed, in which browser and at which step; the JSON one, written to its file, gives the names.
        command = [str(ROOT / "node_modules/.bin/playwright"), "test", "--reporter=line,json"]
        environment = os.environ | {"PLAYWRIGHT_JSON_OUTPUT_FILE": str(report)}
        started = time.monotonic()
        run, overran = run_journeys(command, environment)
        seconds = time.monotonic() - started
        said = run.stdout + run.stderr
        print(f"Every step's screenshot, in both browsers, and the screen a journey failed at: {JOURNEY_SCREENSHOTS}")
        if overran:
            print(said)
            print(
                f"The journeys took more than {JOURNEYS_LIMIT_SECONDS // 60} minutes and were stopped. "
                "Prune them; their limit is never raised (spec #34)."
            )
            return 1
        if run.returncode != 0:
            print(said)
            # Playwright's own advice for these two points away from this repository's way of fixing them.
            if "Executable doesn't exist" in said:
                print("The browser engines aren't installed at the version Playwright pins: run scripts/set-up.")
            if "is already used" in said:
                print("Something already holds the Front desk's port, perhaps scripts/run-on-the-mac: stop it first.")
            return 1
        journeys = journey_tests(json.loads(report.read_text()))
    # Building the page and starting the programs are part of the journeys' limit, so of their time.
    keep_timings("journeys", JOURNEYS_LIMIT_SECONDS, seconds, {JOURNEY_FOLDER: seconds})
    print(f"What a person can do, start to finish: {len(journeys)}, each in Safari's engine and Android's Chrome")
    print_test_names(journeys)
    return 0


def run_journeys(command: list[str], environment: dict[str, str]) -> tuple[subprocess.CompletedProcess[str], bool]:
    """Runs the journeys, and whether they overran their limit. An overrun stops them as Ctrl-C would, so Playwright
    stops the programs it started and says which journeys were still running."""
    with subprocess.Popen(
        command,
        cwd=ROOT,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    ) as process:
        overran = False
        try:
            stdout, stderr = process.communicate(timeout=JOURNEYS_LIMIT_SECONDS)
        except subprocess.TimeoutExpired:
            overran = True
            os.killpg(process.pid, signal.SIGINT)
            try:
                # Stopping the programs takes seconds; half a minute more means Playwright itself is stuck.
                stdout, stderr = process.communicate(timeout=30)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                stdout, stderr = process.communicate()
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr), overran


def journey_tests(report: Any) -> list[Test]:
    """Each journey once, from Playwright's JSON report, though it ran in both browsers; a describe block, if any,
    is its feature, as in the seams' list."""
    journeys: list[Test] = []

    def gather(suite: Any, features: list[str]) -> None:
        for spec in suite.get("specs", []):
            journey = Test(JOURNEYS_TITLE, " › ".join(features), spec["title"])
            if journey not in journeys:
                journeys.append(journey)
        for inner in suite.get("suites", []):
            gather(inner, [*features, inner["title"]])

    for file in report["suites"]:
        gather(file, [])
    return journeys


def python_tests(scratch: Path, deadline: float) -> tuple[list[Test], dict[str, float]]:
    """The Python seams' tests, and each seam's time: its tests' own, from pytest's report, without pytest starting."""
    seams = [path for path in PYTHON_SEAMS if (ROOT / path).is_file()]
    if not seams:
        return [], {}
    report = scratch / "pytest.xml"
    # pytest's exit code 5 means a seam file holds no tests yet.
    run_seam_tests([sys.executable, "-m", "pytest", "-q", f"--junitxml={report}", *seams], deadline, passing={0, 5})
    tests = []
    seconds = dict.fromkeys(seams, 0.0)
    for case in ElementTree.parse(report).getroot().iter("testcase"):
        # pytest names a test's place "tests.test_front_desk.TestRefunds": its folder, file and class.
        folder, file, *test_class = case.get("classname", "").split(".")
        seam = f"{folder}/{file}.py"
        seconds[seam] += float(case.get("time", "0"))
        tests.append(
            Test(
                PYTHON_SEAMS[seam].title,
                readable_feature("".join(test_class)),
                case.get("name", "").removeprefix("test_").replace("_", " "),
            )
        )
    return tests, seconds


def phone_page_tests(scratch: Path, deadline: float) -> list[Test]:
    if not (ROOT / PHONE_PAGE_SEAM).is_file():
        return []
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
        deadline,
        passing={0},
    )
    return [
        # A describe block is the feature, as a test class is in Python; Vitest's names are already sentences.
        Test(PHONE_PAGE_TITLE, " › ".join(result["ancestorTitles"]), result["title"])
        for file in json.loads(report.read_text())["testResults"]
        for result in file["assertionResults"]
    ]


def run_seam_tests(command: list[str], deadline: float, passing: set[int]) -> None:
    """Runs one test runner in what is left of the suite's budget; SuiteFailed carries what it said on a failure."""
    run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=deadline - time.monotonic())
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
