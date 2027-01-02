import os
import re
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import assert_never

from lint.between_files import PAGE
from lint.files import TOP, is_generated, is_shell, listed
from lint.rules import is_test
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.machine_memory import a_run

_MEMORY_MB = 2_100
_USED_UNSEEN_BY_VULTURE: Mapping[str, str] = {
    "pytest_*": "pytest calls its hooks by name",
    "should_exit": "uvicorn reads it",
    "capture_signals": "uvicorn calls it",
    "met_in": "only tests call it, and vulture isn't given them",
}
_COLOUR = re.compile(r"\x1b\[[\d;]*m")
_NAMES_A_BREACH = re.compile(
    r"^(?!file:)\S+:\d+:|^\S+\(\d+,\d+\): |^::(?:error|warning) |^Unused |^Clone found| BROKEN$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class _Kept:
    pass


@dataclass(frozen=True)
class _Broken:
    said: str


@dataclass(frozen=True)
class _CouldNotRun:
    why: str


type _Outcome = _Kept | _Broken | _CouldNotRun


def main() -> int:
    with a_run("lint", SystemClock(), megabytes=_MEMORY_MB):
        return _linted()


def _linted() -> int:
    commands = _commands([path for path in listed() if not is_generated(path)])
    with ThreadPoolExecutor() as pool:
        outcomes = list(pool.map(_outcome_of, commands))
    for command, outcome in zip(commands, outcomes, strict=True):
        name = Path(command[0]).name
        match outcome:
            case _Kept():
                pass
            case _Broken(said):
                print(*(f"{name}: {line}" for line in said.splitlines() if line.strip()), sep="\n")
            case _CouldNotRun(why):
                print(f"{name}: couldn't run, so its rules weren't checked: {' '.join(command[:3])}\n{why}")
            case _:
                assert_never(outcome)
    if any(isinstance(outcome, _Broken) for outcome in outcomes):
        return 1
    if any(isinstance(outcome, _CouldNotRun) for outcome in outcomes):
        return 2
    print("Every rule is kept.")
    return 0


def _outcome_of(command: Sequence[str]) -> _Outcome:
    settings = {**os.environ, "NO_COLOR": "1", "PYTHONPATH": str(TOP / "src")}
    try:
        ran = subprocess.run(command, cwd=TOP, env=settings, capture_output=True, text=True, check=False)
    except FileNotFoundError as missing:
        return _CouldNotRun(str(missing))
    if ran.returncode == 0:
        return _Kept()
    said = _COLOUR.sub("", ran.stdout + ran.stderr).strip()
    if ran.returncode > 0 and _NAMES_A_BREACH.search(said):
        return _Broken(said)
    return _CouldNotRun(f"exit {ran.returncode}\n{said}".strip())


def _commands(paths: Sequence[PurePath]) -> list[list[str]]:
    python = _ending(paths, ".py")
    page = _ending(paths, ".ts", ".tsx")
    views = [path for path in page if path.startswith(f"{PAGE}/") and not path.startswith(f"{PAGE}/core/")]
    outside_core = [path for path in page if not path.startswith(f"{PAGE}/core/")]
    scripts = _ending(paths, ".js", ".mjs")
    styles = _ending(paths, ".css")
    shell = [str(path) for path in paths if is_shell(path)]
    shipped = [path for path in python if not is_test(PurePath(path))]
    node = "node_modules/.bin/"
    biome = [f"{node}biome", "check", "--error-on-warnings", "--reporter=github", "--max-diagnostics=none"]
    knip = [f"{node}knip", "--config=lint/knip.json", "--production", "--include=files,exports,types,enumMembers"]
    return [
        [sys.executable, "-m", "lint.ours"],
        [sys.executable, "-m", "lint.same_answers"],
        [sys.executable, "-m", "lint.shallow"],
        ["ruff", "check", "--config=lint/ruff.toml", "--output-format=concise", "."],
        ["ruff", "format", "--config=lint/ruff.toml", "--check", "--output-format=concise", "."],
        ["mypy", "--config-file=lint/mypy.ini", *python],
        ["lint-imports", "--config=lint/import-linter.toml", "--no-cache"],
        ["vulture", f"--ignore-names={','.join(_USED_UNSEEN_BY_VULTURE)}", *shipped],
        [*biome, *page, *scripts, *styles, *_ending(paths, ".html")],
        [f"{node}tsc", "--build", "--force"],
        knip,
        [f"{node}jscpd", "--reporters=console", "--exit-code=1", *python, *page, *styles],
        [f"{node}ast-grep", "scan", "--config=lint/sgconfig.yml", "--report-style=short", *python, *page, *scripts],
        [f"{node}stylelint", "--config=lint/stylelint.json", "--config-basedir=.", "--formatter=unix", *styles],
        ["node", "lint/views.mjs", *views],
        ["node", "lint/asks_of_core.mjs", *outside_core],
        ["shellcheck", "--external-sources", "--format=gcc", *shell],
    ]


def _ending(paths: Iterable[PurePath], *endings: str) -> list[str]:
    return [str(path) for path in paths if path.suffix in endings]


if __name__ == "__main__":
    sys.exit(main())
