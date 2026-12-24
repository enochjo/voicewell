"""Keeps a file generated from what defines it, never edited by hand. The program that generates one is asked to
`write` it, or to `check`, changing no file, that it is exactly what `write` would make."""

import difflib
import re
import sys
from collections.abc import Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_WRITE_COMMAND = f"uv run python scripts/checks/{Path(sys.argv[0]).name} write"

_EXPORT = re.compile(r"^export (?:async )?(?:function|const|let|class|interface|type|enum) ")


def keep_generated(files: Mapping[Path, str]) -> None:
    """Does what this program was asked for each of `files`, which should hold the text beside it. A `check` that finds one
    differs prints how and exits 1."""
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
    """How `file` differs from `text`, or "" when it holds just that."""
    kept = file.read_text() if file.is_file() else ""
    name = str(file.relative_to(ROOT))
    return "".join(difflib.unified_diff(kept.splitlines(True), text.splitlines(True), name, "generated"))


def typescript_file(typescript: str, module: str) -> str:
    """The whole file of `typescript`, generated from the Python `module`: a program's interface, so every export is
    marked @public for other programs, and the tests beside it, to import."""
    return (
        f"// Generated from {module} by `{_WRITE_COMMAND}`.\n"
        f"// Not edited by hand: scripts/check fails when this differs from what that generates.\n\n"
        f"{_marked_public(typescript)}"
    )


def _marked_public(typescript: str) -> str:
    """`typescript` with each export's doc comment starting with @public, or a doc comment of only that added."""
    marked: list[str] = []
    for line in typescript.split("\n"):
        if _EXPORT.match(line):
            if marked and marked[-1].rstrip().endswith("*/"):
                start = max(at for at, kept in enumerate(marked) if kept.lstrip().startswith("/**"))
                marked[start] = marked[start].replace("/**", "/** @public", 1)
            else:
                marked.append("/** @public */")
        marked.append(line)
    return "\n".join(marked)
