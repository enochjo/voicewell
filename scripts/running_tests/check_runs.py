import ast
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from checkout import ROOT, SEAM_TEST, kept_files
from results import COULDNT_RUN, RESULTS_SETTING, Result, code_now, keep_and_find_unreliable, read
from run_of_tests import a_run_of_tests, started_as
from searched import seeds

from voicewell.shared.clock.adapter import SystemClock

_HANG_STOP_SECONDS = 10 * 60
_STOP_GRACE_SECONDS = 30
_MINUTE_SECONDS = 60

_ON_THE_HELD_PHONE = "src/voicewell/test_faked_voicewell/"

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
    seconds: float
    said: str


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


def _searches_further(file: str) -> bool:
    return any(
        isinstance(node, ast.ImportFrom)
        and node.module == seeds.__module__
        and seeds.__name__ in (each.name for each in node.names)
        for node in ast.walk(ast.parse((ROOT / file).read_text(), filename=file))
    )


def _run_at_once(files: Sequence[str]) -> int:
    with a_run_of_tests(started_as(), megabytes=0):
        return _run({file: _WholeFile() for file in files}, at_once=os.cpu_count() or 1)


def _run(picks: Mapping[str, _Picked], *, at_once: int) -> int:
    started = _seconds()
    stops_at = started + _HANG_STOP_SECONDS
    with ThreadPoolExecutor(at_once) as pool:
        runs = pool.map(lambda pick: _run_and_keep_results(pick, stops_at, is_alone=at_once == 1), picks.items())
        outcomes = _outcomes(zip(picks, runs, strict=True))
        if outcomes is None:
            pool.shutdown(cancel_futures=True)
            return 1
    return _told_in_all(outcomes, took=_as_duration(_seconds() - started))


def _outcomes(runs: Iterable[tuple[str, _Ended]]) -> Mapping[str, int] | None:
    outcomes = {}
    for file, ran in runs:
        if ran.said:
            _say(ran.said)
        ended = ran.status
        if ended is None:
            _say(
                f"The Tests: still running at {_as_duration(_HANG_STOP_SECONDS)}, the Hang stop, so stopped in {file}. "
                "It looks stuck, not slow. What it said up to then is above."
            )
            return None
        outcomes[file] = ended
        said = {0: "passed", COULDNT_RUN: "COULDN'T RUN"}.get(ended, "FAILED")
        _say("\n".join([f"{said}  {file} in {_as_duration(ran.seconds)}", *ran.unreliable]))
    return outcomes


def _told_in_all(outcomes: Mapping[str, int], *, took: str) -> int:
    failed = [file for file, ended in outcomes.items() if ended not in {0, COULDNT_RUN}]
    not_run = [file for file, ended in outcomes.items() if ended == COULDNT_RUN]
    if not_run:
        _say(f"Couldn't run, which says nothing of the code: {', '.join(not_run)}.")
    if failed:
        _say(f"The Tests failed in {took}, in {', '.join(failed)}.")
        return 1
    if not_run:
        return 2
    _say(f"The Tests passed in {took}.")
    return 0


def _run_and_keep_results(pick: tuple[str, _Picked], hang_stop_at: float, *, is_alone: bool) -> _Ended:
    file, its = pick
    started = _seconds()
    with tempfile.TemporaryDirectory() as folder, (Path(folder) / "said").open("w+b") as said:
        results = Path(folder) / "results"
        results.touch()
        code = code_now()
        ended = _run_until_hang_stop(file, its, hang_stop_at, results=results, says_to=None if is_alone else said)
        told = read(results)
        if ended == COULDNT_RUN and any(one.why_failed is not None for one in told):
            ended = 1
        if ended is None:
            told.append(
                Result(_to_its_end(file, its), f"still running at {_as_duration(_HANG_STOP_SECONDS)}, the Hang stop")
            )
        elif ended == 0:
            told.append(Result(_to_its_end(file, its), None))
        said.seek(0)
        return _Ended(ended, keep_and_find_unreliable(told, code), _seconds() - started, said.read().decode().strip())


def _to_its_end(file: str, its: _Picked) -> str:
    match its:
        case _WholeFile():
            return f"{file}, to its end"
        case _SomeTests(tests):
            return f"{', '.join(test.picked_by for test in tests)} in {file}, to the end"


def _run_until_hang_stop(
    file: str, its: _Picked, hang_stop_at: float, *, results: Path, says_to: IO[bytes] | None
) -> int | None:
    settings = {**os.environ, RESULTS_SETTING: str(results), "HF_HUB_OFFLINE": "1"}
    with subprocess.Popen(_command_of(file, its), cwd=ROOT, env=settings, stdout=says_to, stderr=says_to) as process:
        ended = _ended_within(max(hang_stop_at - _seconds(), 0), process)
        if ended is None:
            process.send_signal(signal.SIGINT)
            if _ended_within(_STOP_GRACE_SECONDS, process) is None:
                process.kill()
        return ended


def _ended_within(seconds: float, process: subprocess.Popen[bytes]) -> int | None:
    try:
        return process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        return None


def _command_of(file: str, its: _Picked) -> list[str]:
    pytest = [sys.executable, "-u", "-m", "pytest", "-q", "--no-summary", "-p", "pytest_progress"]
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
            sys.exit(_run_at_once([file for file in _test_files() if not file.startswith(_ON_THE_HELD_PHONE)]))
        case ["nightly"]:
            further = [file for file in _test_files() if file.endswith(".py") and _searches_further(file)]
            sys.exit(_run_at_once(further) if further else "No test takes seeds from searched.py, so none ran.")
        case ["tests", *names]:
            with a_run_of_tests(started_as(), megabytes=0):
                try:
                    picks = _picked(names)
                except _Refused as refused:
                    print(refused, file=sys.stderr)
                    sys.exit(2)
                sys.exit(_run(picks, at_once=1))
        case _:
            sys.exit("Usage: check_runs.py tests <name>... | all | nightly")
