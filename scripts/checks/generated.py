import difflib
import sys
from collections.abc import Mapping
from pathlib import Path

from checkout import ROOT

_WRITE_COMMAND = "scripts/check write"


def keep_generated(files: Mapping[Path, str]) -> None:
    match sys.argv[1:]:
        case ["write"]:
            for file, text in files.items():
                file.write_text(text)
        case ["check"]:
            differing = [_differing(file, text) for file, text in files.items()]
            if any(differing):
                sys.exit("\n".join([*filter(None, differing), f"Run {_WRITE_COMMAND}"]))
        case _:
            sys.exit(f"Usage: {Path(sys.argv[0]).name} write | check")


def _differing(file: Path, text: str) -> str:
    kept = file.read_text(encoding="utf-8") if file.is_file() else ""
    name = str(file.relative_to(ROOT))
    before, after = (written.splitlines(keepends=True) for written in (kept, text))
    return "".join(difflib.unified_diff(before, after, name, "generated"))


def typescript_file(typescript: str, *, module: str) -> str:
    return (
        f"// Generated from {module} by `{_WRITE_COMMAND}`.\n"
        f"// Not edited by hand: scripts/check fails when this differs from what that generates.\n\n"
        f"{typescript}"
    )
