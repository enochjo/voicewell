import re
import subprocess
from pathlib import Path, PurePath

TOP = Path(__file__).resolve().parent.parent
_LOCK_FILES = frozenset({"uv.lock", "package-lock.json"})


def listed() -> list[PurePath]:
    command = ("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    said = subprocess.run(command, cwd=TOP, check=True, capture_output=True, text=True).stdout
    paths = [PurePath(name) for name in sorted(set(said.split("\0"))) if (TOP / name).is_file()]
    return [path for path in paths if path.name not in _LOCK_FILES]


def module_of(path: PurePath) -> str:
    return ".".join(path.with_suffix("").parts[1:]).removesuffix(".__init__")


def is_generated(path: PurePath) -> bool:
    return path.suffix == ".ts" and _first_line(path).startswith(b"// Generated from ")


def is_shell(path: PurePath) -> bool:
    if path.suffix:
        return path.suffix == ".sh"
    return re.match(rb"#!.*\b(?:ba|z)?sh\b", _first_line(path)) is not None


def _first_line(path: PurePath) -> bytes:
    with (TOP / path).open("rb") as file:
        return file.readline()
