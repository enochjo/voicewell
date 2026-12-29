import functools
import re
import subprocess
from collections.abc import Sequence
from fnmatch import fnmatch
from pathlib import Path, PurePath

TOP = Path(__file__).resolve().parent.parent
_LOCK_FILES = frozenset({"uv.lock", "package-lock.json"})


def listed() -> list[PurePath]:
    command = ("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    said = subprocess.run(command, cwd=TOP, check=True, capture_output=True, text=True).stdout
    paths = [PurePath(name) for name in sorted(set(said.split("\0"))) if (TOP / name).is_file()]
    return [path for path in paths if path.name not in _LOCK_FILES]


def is_deployed(path: PurePath) -> bool:
    return not any(path.is_relative_to(left_out) or fnmatch(str(path), left_out) for left_out in _left_out())


@functools.cache
def _left_out() -> Sequence[str]:
    lines = (TOP / ".dockerignore").read_text().splitlines()
    return [line.rstrip("/").replace("**/", "*") for line in lines if line.startswith("src/")]


def is_generated(path: PurePath) -> bool:
    return path.suffix == ".ts" and _first_line(path).startswith(b"// Generated from ")


def is_shell(path: PurePath) -> bool:
    if path.suffix:
        return path.suffix == ".sh"
    return re.match(rb"#!.*\b(?:ba|z)?sh\b", _first_line(path)) is not None


def _first_line(path: PurePath) -> bytes:
    with (TOP / path).open("rb") as file:
        return file.readline()
