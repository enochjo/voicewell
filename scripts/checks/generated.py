"""Keeps a file generated from what defines it, never edited by hand. The program that generates one is asked to
`write` it, or to `check`, changing no file, that it is exactly what `write` would make."""

import difflib
import re
import sys
from pathlib import Path

# This checkout's, or a commit's own files as the pre-commit hook lays them out.
ROOT = Path(__file__).resolve().parents[2]
WRITE_COMMAND = f"uv run python scripts/checks/{Path(sys.argv[0]).name} write"

_EXPORT = re.compile(r"^export (?:async )?(?:function|const|let|class|interface|type|enum) ")


def keep_generated(file: Path, text: str, defined_by: str) -> None:
    """Does what this program was asked for `file`, which should hold `text`, made from `defined_by`. It returns only
    from a `check` that found the file right; one that didn't prints what differs and exits 1."""
    match sys.argv[1:]:
        case ["write"]:
            file.write_text(text)
            sys.exit()
        case ["check"]:
            kept = file.read_text() if file.is_file() else ""
            if kept != text:
                name = str(file.relative_to(ROOT))
                sys.stdout.writelines(
                    difflib.unified_diff(kept.splitlines(True), text.splitlines(True), name, "generated")
                )
                sys.exit(f"\n{name} differs from {defined_by}. Run {WRITE_COMMAND}")
        case _:
            sys.exit(f"Usage: {Path(sys.argv[0]).name} write | check")


def typescript_file(typescript: str, module: str, defined_by: str) -> str:
    """The whole file of `typescript`, generated from `defined_by` in the Python `module`: a program's interface, so
    every export is marked @public for other programs, and the tests beside it, to import."""
    return (
        f"// Generated from {module} by `{WRITE_COMMAND}`.\n"
        f"// Not edited by hand: scripts/check fails when this differs from {defined_by}.\n\n"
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
