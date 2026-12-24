"""`tests <name>...` runs the Tests named. `all`, for GitHub's workflow alone, runs every one but the iPhone's. Both say
how each test file and failure went as it comes, and fail when a test fails or the run hits its Hang stop."""

import ast
import json
import os
import platform
import re
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from checkout import ROOT, SEAM_TEST, kept_files
from memory_budget import a_run, started_as

# A run still going this long is stuck, not slow. Guessed, well above any run seen so far.
HANG_STOP_SECONDS = 10 * 60
# Stopping a test runner takes seconds, so one still going half a minute after Ctrl-C is stuck in stopping too.
STOP_GRACE_SECONDS = 30

# The simulated iPhone is only on the Mac.
ON_THE_IPHONE = "src/voicewell/test_on_the_mac.py"

VITEST = str(ROOT / "node_modules/.bin/vitest")


@dataclass(frozen=True)
class Test:
    """One test: its file, what its test runner picks it by, and its name, as a sentence."""

    file: str
    picked_by: str
    name: str


@dataclass(frozen=True)
class WholeFile:
    """Every test in one file."""


@dataclass(frozen=True)
class SomeTests:
    """The tests picked of one file, one at least."""

    tests: tuple[Test, ...]


# What to run of one test file.
type Picked = WholeFile | SomeTests


class Refused(Exception):
    """The names given can't be run; the message says why, and what can be named."""


def test_files() -> list[str]:
    """Every test file git would keep, the Python ones first."""
    tests = [path for path in kept_files() if SEAM_TEST.search(path)]
    return sorted(tests, key=lambda path: (not path.endswith(".py"), path))


def tests_in(files: list[str]) -> list[Test]:
    """Every test in these files, in Python and TypeScript alike."""
    found = [test for file in files if file.endswith(".py") for test in python_tests(file)]
    typescript = [file for file in files if not file.endswith(".py")]
    if typescript:
        # Read by running each file's own code, as a test's name may be made by it.
        command = [VITEST, "list", "--json", "--no-static-parse", *typescript]
        listed = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, text=True, check=True).stdout
        for test in json.loads(listed):
            file = Path(test["file"]).relative_to(ROOT).as_posix()
            found.append(Test(file, test["name"], test["name"].rsplit(" > ", 1)[-1]))
    return found


def python_tests(file: str) -> list[Test]:
    """A Python file's tests, by the names pytest finds tests by."""
    found = []
    body = ast.parse((ROOT / file).read_text(), filename=file).body
    classes = [node for node in body if isinstance(node, ast.ClassDef) and node.name.startswith("Test")]
    for inside, within in [(f"{file}::", body), *((f"{file}::{one.name}::", one.body) for one in classes)]:
        for node in within:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith("test_"):
                found.append(Test(file, inside + node.name, node.name.removeprefix("test_").replace("_", " ")))
    return found


def picked(names: list[str]) -> dict[str, Picked]:
    """What the names pick, by test file. A name after a file is looked for in that file alone. Raises Refused."""
    files = test_files()
    picks: dict[str, Picked] = {}
    within: str | None = None
    if not names:
        raise Refused(f"Name what to test.\n{what_can_be_named(files)}")
    for name in names:
        if not name.strip() or "*" in name:
            raise Refused(f'"{name}" names no one thing to test; no * is taken.\n{what_can_be_named(files)}')
        path = Path(os.path.relpath(ROOT / name, ROOT)).as_posix()
        if path in files:
            if path in picks:
                raise Refused(f"{path} is named already: name it once, then each part of a name to look for in it.")
            within = path
            picks[path] = WholeFile()
            continue
        tests = one_files_tests(name, tests_in([within] if within else files), within, files)
        picks[tests[0].file] = with_tests(picks.get(tests[0].file), tests)
    return picks


def with_tests(before: Picked | None, tests: list[Test]) -> SomeTests:
    """`tests` beside those picked `before` of their file, in place of all of it."""
    return SomeTests((*(before.tests if isinstance(before, SomeTests) else ()), *tests))


def one_files_tests(part: str, tests: list[Test], within: str | None, files: list[str]) -> list[Test]:
    """The tests whose names hold `part`, in upper or lower case, all in one file. Raises Refused."""
    sought = part.removeprefix("test_").replace("_", " ").lower()
    matching = [test for test in tests if sought in test.name.replace("_", " ").lower()]
    holding = list(dict.fromkeys(test.file for test in matching))
    if not matching and within:
        its = "\n".join(f"  {test.name}" for test in tests)
        raise Refused(f'No test in {within} has "{part}" in its name. Its tests are:\n{its}')
    if not matching:
        raise Refused(f'Nothing is named "{part}".\n{what_can_be_named(files)}')
    if len(holding) > 1:
        counted = "\n".join(f"  {file}: {sum(test.file == file for test in matching)}" for file in holding)
        raise Refused(
            f'"{part}" is in the names of tests in {len(holding)} files:\n{counted}\n'
            f'Give more of the name, or the file before it: scripts/test {holding[0]} "{part}"'
        )
    return matching


def what_can_be_named(files: list[str]) -> str:
    return "\n".join(
        [
            "Name one or more of:",
            '  part of a test\'s name: scripts/test "<part>"',
            f'  part of a test\'s name in one file: scripts/test {files[0]} "<part>"',
            "  a test file:",
            *(f"    {file}" for file in files),
        ]
    )


def run(picks: dict[str, Picked]) -> int:
    """Runs what was picked, each file even after one fails, saying how each went: 0 when all pass, else 1."""
    started = time.monotonic()
    outcomes = {}
    for file, its in picks.items():
        from_here = time.monotonic()
        passed = run_until_hang_stop(file, its, started + HANG_STOP_SECONDS)
        if passed is None:
            say(
                f"The Tests: still running at {as_duration(HANG_STOP_SECONDS)}, the Hang stop, so stopped in {file}. "
                "It looks stuck, not slow. What it said up to then is above."
            )
            return 1
        outcomes[file] = passed
        say(f"{'passed' if passed else 'FAILED'}  {file} in {as_duration(time.monotonic() - from_here)}")
    failed = [file for file, passed in outcomes.items() if not passed]
    took = as_duration(time.monotonic() - started)
    say(f"The Tests failed in {took}, in {', '.join(failed)}." if failed else f"The Tests passed in {took}.")
    return 1 if failed else 0


def run_until_hang_stop(file: str, its: Picked, hang_stop_at: float) -> bool | None:
    """Whether what was picked of one test file passes, its test runner saying each failure as it comes; None if it
    was still running at the Hang stop, and so was stopped, as by Ctrl-C."""
    with subprocess.Popen(command_of(file, its), cwd=ROOT) as process:
        try:
            return process.wait(timeout=max(hang_stop_at - time.monotonic(), 0)) == 0
        except subprocess.TimeoutExpired:
            process.send_signal(signal.SIGINT)
            try:
                process.wait(timeout=STOP_GRACE_SECONDS)
            except subprocess.TimeoutExpired:
                process.kill()
            return None


def command_of(file: str, its: Picked) -> list[str]:
    """What runs what was picked of one test file."""
    pytest = [sys.executable, "-u", "-m", "pytest", "-q", "--no-summary", "-p", "pytest_progress"]
    vitest = [VITEST, "run", "--reporter=./scripts/running_tests/vitest_progress.mjs", file]
    match its:
        case WholeFile():
            return [*pytest, file] if file.endswith(".py") else vitest
        case SomeTests(tests) if file.endswith(".py"):
            return [*pytest, *(test.picked_by for test in tests)]
        case SomeTests(tests):
            return [*vitest, f"--testNamePattern=^(?:{'|'.join(re.escape(test.picked_by) for test in tests)})$"]


def say(said: str) -> None:
    """Prints at once, also to a file."""
    print(said, flush=True)


def as_duration(seconds: float) -> str:
    """95.2 reads as "1 min 35 s", and 7.04 as "7.0 s"."""
    if seconds < 60:
        return f"{seconds:.1f} s"
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} min {rest} s" if rest else f"{minutes} min"


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["all"]:
            if platform.system() == "Darwin":
                sys.exit("Only GitHub runs this. Name what your change touches: scripts/test says what can be named.")
            with a_run(started_as()):
                sys.exit(run({file: WholeFile() for file in test_files() if file != ON_THE_IPHONE}))
        case ["tests", *names]:
            with a_run(started_as()):
                try:
                    picks = picked(names)
                except Refused as refused:
                    print(refused, file=sys.stderr)
                    sys.exit(2)
                sys.exit(run(picks))
        case _:
            sys.exit("Usage: check_runs.py tests <name>... | all")
