"""Keeps docs/research/_index.md, the list of research notes by title, generated from the notes and never edited by
hand, so an agent can see what was already measured without opening every note.

`write` regenerates the list; the Claude edit hook runs it after a research note is edited. `check`, run by
scripts/check, changes no file: it exits 1 when the list isn't exactly what `write` would make, as when a note was
added, renamed or deleted without it.
"""

import sys
from pathlib import Path

RESEARCH = Path(__file__).resolve().parent.parent / "docs/research"
INDEX = RESEARCH / "_index.md"
WRITE_COMMAND = "uv run python scripts/research_index.py write"


def research_index() -> str:
    lines = [
        "# Research notes",
        "",
        f"<!-- Generated from each note's first heading by `{WRITE_COMMAND}`. Not edited by hand. -->",
        "",
    ]
    for note in sorted(RESEARCH.glob("*.md")):
        if note != INDEX:
            title = next(line[2:] for line in note.read_text().splitlines() if line.startswith("# "))
            lines.append(f"- [{title}]({note.name})")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["write"]:
            INDEX.write_text(research_index())
        case ["check"]:
            if not INDEX.is_file() or INDEX.read_text() != research_index():
                sys.exit(f"docs/research/_index.md doesn't list the research notes as they are. Run {WRITE_COMMAND}")
        case _:
            sys.exit("Usage: research_index.py write | check")
