import ast
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from checkout import ROOT, SEAM_TEST, kept_files
from results import COULDNT_RUN, RESULTS_SETTING, Result, code_now, keep_and_find_unreliable, read
from run_of_tests import a_run_of_tests, started_as

from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.machine_memory import other_checkouts_busy

_HANG_STOP_SECONDS = 10 * 60
_STOP_GRACE_SECONDS = 30
_MINUTE_SECONDS = 60

_ON_THE_IPHONE = "src/voicewell/test_faked_voicewell.py"
_ON_A_MAC = sys.platform == "darwin"
_MOST_OTHER_CHECKOUTS_BUSY = 1
_KEPT_HERE_SETTING = "VOICEWELL_TESTS_HERE"

_VITEST = str(ROOT / "node_modules/.bin/vitest")

_seconds = SystemClock().machine_seconds


@dataclass(frozen=True)
class _Test:
    file: str
    picked_by: str
    name: str


@dataclass(frozen=True)
class _Ended:
    status: int | None
    unreliable: Sequence[str]


@dataclass(frozen=True)
class _WholeFile:
    pass


@dataclass(frozen=True)
class _SomeTests:
    tests: tuple[_Test, ...]


type _Picked = _WholeFile | _SomeTests


class _Refused(Exception):
    pass


def _test_files() -> list[str]:
    tests = [path for path in kept_files() if SEAM_TEST.search(path)]
    return sorted(tests, key=lambda path: (not path.endswith(".py"), path))


def _tests_in(files: Sequence[str]) -> list[_Test]:
    found = [test for file in files if file.endswith(".py") for test in _python_tests(file)]
    typescript = [file for file in files if not file.endswith(".py")]
    if typescript:
        command = [_VITEST, "list", "--json", "--no-static-parse", *typescript]
        listed = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, text=True, check=True).stdout
        for test in json.loads(listed):
            file = Path(test["file"]).relative_to(ROOT).as_posix()
            found.append(_Test(file, test["name"], test["name"].rsplit(" > ", 1)[-1]))
    return found


def _python_tests(file: str) -> list[_Test]:
    body = ast.parse((ROOT / file).read_text(), filename=file).body
    classes = [node for node in body if isinstance(node, ast.ClassDef) and node.name.startswith("Test")]
    return [
        _Test(file, inside + node.name, node.name.removeprefix("test_").replace("_", " "))
        for inside, within in [(f"{file}::", body), *((f"{file}::{one.name}::", one.body) for one in classes)]
        for node in within
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith("test_")
    ]


def _picked(names: Sequence[str]) -> dict[str, _Picked]:
    files = _test_files()
    picks: dict[str, _Picked] = {}
    within: str | None = None
    if not names:
        raise _Refused(f"Name what to test.\n{_what_can_be_named(files)}")
    for name in names:
        if not name.strip() or "*" in name:
            raise _Refused(f'"{name}" names no one thing to test; no * is taken.\n{_what_can_be_named(files)}')
        path = Path(os.path.relpath(ROOT / name, ROOT)).as_posix()
        if path in files:
            if path in picks:
                raise _Refused(f"{path} is named already: name it once, then each part of a name to look for in it.")
            within = path
            picks[path] = _WholeFile()
            continue
        tests = _one_files_tests(name, _tests_in([within] if within else files), within=within, files=files)
        picks[tests[0].file] = _with_tests(picks.get(tests[0].file), tests)
    return picks


def _with_tests(before: _Picked | None, tests: Sequence[_Test]) -> _SomeTests:
    return _SomeTests((*(before.tests if isinstance(before, _SomeTests) else ()), *tests))


def _one_files_tests(part: str, tests: Sequence[_Test], *, within: str | None, files: Sequence[str]) -> list[_Test]:
    sought = part.removeprefix("test_").replace("_", " ").lower()
    matching = [test for test in tests if sought in test.name.replace("_", " ").lower()]
    holding = list(dict.fromkeys(test.file for test in matching))
    if not matching and within:
        its = "\n".join(f"  {test.name}" for test in tests)
        raise _Refused(f'No test in {within} has "{part}" in its name. Its tests are:\n{its}')
    if not matching:
        raise _Refused(f'Nothing is named "{part}".\n{_what_can_be_named(files)}')
    if len(holding) > 1:
        counted = "\n".join(f"  {file}: {sum(test.file == file for test in matching)}" for file in holding)
        raise _Refused(
            f'"{part}" is in the names of tests in {len(holding)} files:\n{counted}\n'
            f'Give more of the name, or the file before it: scripts/test {holding[0]} "{part}"'
        )
    return matching


def _what_can_be_named(files: Sequence[str]) -> str:
    return "\n".join(
        [
            "Name one or more of:",
            '  part of a test\'s name: scripts/test "<part>"',
            f'  part of a test\'s name in one file: scripts/test {files[0]} "<part>"',
            "  a test file:",
            *(f"    {file}" for file in files),
        ]
    )


def _refuse_on_a_crowded_mac(picks: Mapping[str, _Picked], busy: Sequence[str]) -> None:
    need_no_iphone = any(file != _ON_THE_IPHONE for file in picks)
    crowded = _ON_A_MAC and len(busy) > _MOST_OTHER_CHECKOUTS_BUSY
    if need_no_iphone and crowded and not os.environ.get(_KEPT_HERE_SETTING):
        raise _Refused(
            f"Tests slow down on this Mac when several checkouts test at once, and these are busy: {', '.join(busy)}.\n"
            "Try again once one ends. Or commit and push, then hand the task to the cloud: scripts/cloud <brief file>\n"
            f"If it can't wait and needs this Mac, put {_KEPT_HERE_SETTING}=1 before the command."
        )


def _run(picks: Mapping[str, _Picked]) -> int:
    started = _seconds()
    outcomes = {}
    for file, its in picks.items():
        from_here = _seconds()
        ran = _run_and_keep_results(file, its, started + _HANG_STOP_SECONDS)
        ended = ran.status
        if ended is None:
            _say(
                f"The Tests: still running at {_as_duration(_HANG_STOP_SECONDS)}, the Hang stop, so stopped in {file}. "
                "It looks stuck, not slow. What it said up to then is above."
            )
            return 1
        outcomes[file] = ended
        said = {0: "passed", COULDNT_RUN: "COULDN'T RUN"}.get(ended, "FAILED")
        _say("\n".join([f"{said}  {file} in {_as_duration(_seconds() - from_here)}", *ran.unreliable]))
    failed = [file for file, ended in outcomes.items() if ended not in {0, COULDNT_RUN}]
    not_run = [file for file, ended in outcomes.items() if ended == COULDNT_RUN]
    took = _as_duration(_seconds() - started)
    if not_run:
        _say(f"Couldn't run, which says nothing of the code: {', '.join(not_run)}.")
    if failed:
        _say(f"The Tests failed in {took}, in {', '.join(failed)}.")
        return 1
    if not_run:
        return 2
    _say(f"The Tests passed in {took}.")
    return 0


def _run_and_keep_results(file: str, its: _Picked, hang_stop_at: float) -> _Ended:
    with tempfile.TemporaryDirectory() as folder:
        results = Path(folder) / "results"
        results.touch()
        code = code_now()
        ended = _run_until_hang_stop(file, its, hang_stop_at, results=results)
        told = read(results)
        if ended == COULDNT_RUN and any(one.why_failed is not None for one in told):
            ended = 1
        if ended is None:
            told.append(
                Result(_to_its_end(file, its), f"still running at {_as_duration(_HANG_STOP_SECONDS)}, the Hang stop")
            )
        elif ended == 0:
            told.append(Result(_to_its_end(file, its), None))
        return _Ended(ended, keep_and_find_unreliable(told, code))


def _to_its_end(file: str, its: _Picked) -> str:
    match its:
        case _WholeFile():
            return f"{file}, to its end"
        case _SomeTests(tests):
            return f"{', '.join(test.picked_by for test in tests)} in {file}, to the end"


def _run_until_hang_stop(file: str, its: _Picked, hang_stop_at: float, *, results: Path) -> int | None:
    settings = {**os.environ, RESULTS_SETTING: str(results), "HF_HUB_OFFLINE": "1"}
    with subprocess.Popen(_command_of(file, its), cwd=ROOT, env=settings) as process:
        try:
            return process.wait(timeout=max(hang_stop_at - _seconds(), 0))
        except subprocess.TimeoutExpired:
            process.send_signal(signal.SIGINT)
            try:
                process.wait(timeout=_STOP_GRACE_SECONDS)
            except subprocess.TimeoutExpired:
                process.kill()
            return None


def _command_of(file: str, its: _Picked) -> list[str]:
    pytest = [sys.executable, "-u", "-m", "pytest", "-q", "--no-summary", "-p", "pytest_progress"]
    if file == _ON_THE_IPHONE:
        pytest.append("--capture=no")
    vitest = [_VITEST, "run", "--reporter=./scripts/running_tests/vitest_progress.mjs", file]
    match its:
        case _WholeFile():
            return [*pytest, file] if file.endswith(".py") else vitest
        case _SomeTests(tests) if file.endswith(".py"):
            return [*pytest, *(test.picked_by for test in tests)]
        case _SomeTests(tests):
            return [*vitest, f"--testNamePattern=^(?:{'|'.join(re.escape(test.picked_by) for test in tests)})$"]


def _say(said: str) -> None:
    print(said, flush=True)


def _as_duration(seconds: float) -> str:
    if seconds < _MINUTE_SECONDS:
        return f"{seconds:.1f} s"
    minutes, rest = divmod(round(seconds), _MINUTE_SECONDS)
    return f"{minutes} min {rest} s" if rest else f"{minutes} min"


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["all"] if os.environ.get("GITHUB_ACTIONS") != "true":
            print(
                "Only GitHub runs all the Tests. Name those your change touches: scripts/test <name>...",
                file=sys.stderr,
            )
            sys.exit(2)
        case ["all"]:
            with a_run_of_tests(started_as(), megabytes=0):
                sys.exit(_run({file: _WholeFile() for file in _test_files() if file != _ON_THE_IPHONE}))
        case ["tests", *names]:
            busy = other_checkouts_busy()
            with a_run_of_tests(started_as(), megabytes=0):
                try:
                    picks = _picked(names)
                    _refuse_on_a_crowded_mac(picks, busy)
                except _Refused as refused:
                    print(refused, file=sys.stderr)
                    sys.exit(2)
                sys.exit(_run(picks))
        case _:
            sys.exit("Usage: check_runs.py tests <name>... | all")
