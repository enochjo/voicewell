import os
import re
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from itertools import chain
from pathlib import Path, PurePath

from lint.between_files import PAGE, clashes, lines_kept_twice, same_names_in_a_folder
from lint.decision_records import misdirections
from lint.python_shapes import misshapes
from lint.rules import is_test, refusals

_TOP = Path(__file__).resolve().parent.parent
_COLOUR = re.compile(r"\x1b\[[\d;]*m")
_LOCK_FILES = {"uv.lock", "package-lock.json"}


def main() -> int:
    listed = _listed()
    paths = [path for path in listed if not _is_generated(path)]
    page = {path: (_TOP / path).read_text() for path in listed if path.is_relative_to(PAGE)}
    python = {path: (_TOP / path).read_text() for path in paths if path.suffix == ".py"}
    documents = {path: (_TOP / path).read_text() for path in listed if _guides(path)}
    others = {path: (_TOP / path).read_text() for path in paths if _names_python(path)}
    shell = {path: (_TOP / path).read_text() for path in paths if _is_shell(path)}
    tests = [path for path in python if is_test(path)]
    ours = (
        *_ours(paths),
        *clashes(page),
        *same_names_in_a_folder(python),
        *lines_kept_twice(shell),
        *misshapes(python, others=others, tests=tests),
        *misdirections(documents, listed),
    )
    with ThreadPoolExecutor() as pool:
        said = (*ours, *chain.from_iterable(pool.map(_said, _commands(paths))))
    print(*said or ("Every rule is kept.",), sep="\n")
    return int(bool(said))


def _commands(paths: list[PurePath]) -> list[list[str]]:
    python = _ending(paths, ".py")
    page = _ending(paths, ".ts", ".tsx")
    views = [path for path in page if path.startswith(f"{PAGE}/") and not path.startswith(f"{PAGE}/core/")]
    scripts = _ending(paths, ".js", ".mjs")
    styles = _ending(paths, ".css")
    shell = [str(path) for path in paths if _is_shell(path)]
    shipped = [path for path in python if not is_test(PurePath(path))]
    node = "node_modules/.bin/"
    biome = [f"{node}biome", "check", "--config-path=lint/biome-settings.json", "--error-on-warnings"]
    knip = [f"{node}knip", "--config=lint/knip.json", "--production", "--include=files,exports,types,enumMembers"]
    return [
        ["ruff", "check", "--config=lint/ruff.toml", "--output-format=concise", "."],
        ["ruff", "check", "--isolated", "--preview", "--select=RUF075", "--output-format=concise", "."],
        ["ruff", "format", "--config=lint/ruff.toml", "--check", "."],
        ["mypy", "--config-file=lint/mypy.ini", *python],
        ["lint-imports", "--config=lint/import-linter.toml", "--no-cache"],
        ["vulture", "--ignore-names=pytest_*", *shipped],
        [*biome, "--reporter=github", "--max-diagnostics=none", *page, *scripts, *styles, *_ending(paths, ".html")],
        [f"{node}tsc", "--build", "--force"],
        knip,
        [f"{node}jscpd", "--reporters=console", "--exit-code=1", *python, *page, *styles],
        [f"{node}ast-grep", "scan", "--config=lint/sgconfig.yml", "--report-style=short", *python, *page, *scripts],
        [f"{node}stylelint", "--config=lint/stylelint.json", "--config-basedir=.", "--formatter=unix", *styles],
        ["node", "lint/views.mjs", *views],
        ["shellcheck", "--external-sources", "--format=gcc", *shell],
    ]


def _listed() -> list[PurePath]:
    command = ("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    listed = subprocess.run(command, cwd=_TOP, check=True, capture_output=True, text=True).stdout
    paths = [PurePath(name) for name in sorted(set(listed.split("\0"))) if (_TOP / name).is_file()]
    return [path for path in paths if path.name not in _LOCK_FILES]


def _guides(path: PurePath) -> bool:
    return path.suffix == ".md" and str(path.parent) in {".", "docs/adr", "docs/agents"}


def _names_python(path: PurePath) -> bool:
    return path.suffix in {".sh", ".toml", ".yml"} or _is_shell(path)


def _is_generated(path: PurePath) -> bool:
    if path.suffix != ".ts":
        return False
    with (_TOP / path).open("rb") as file:
        return file.readline().startswith(b"// Generated from ")


def _is_shell(path: PurePath) -> bool:
    if path.suffix:
        return path.suffix == ".sh"
    with (_TOP / path).open("rb") as file:
        return re.match(rb"#!.*\b(?:ba|z)?sh\b", file.readline()) is not None


def _ending(paths: list[PurePath], *endings: str) -> list[str]:
    return [str(path) for path in paths if path.suffix in endings]


def _ours(paths: list[PurePath]) -> Iterator[str]:
    for path in paths:
        body = (_TOP / path).read_bytes()
        if b"\0" not in body:
            yield from refusals(path, body.decode())


def _said(command: list[str]) -> list[str]:
    settings = {**os.environ, "NO_COLOR": "1", "PYTHONPATH": str(_TOP / "src")}
    ran = subprocess.run(command, cwd=_TOP, env=settings, capture_output=True, text=True, check=False)
    lines = _COLOUR.sub("", ran.stdout + ran.stderr).splitlines()
    return [f"{Path(command[0]).name}: {line}" for line in lines if line.strip()] if ran.returncode else []


if __name__ == "__main__":
    sys.exit(main())
