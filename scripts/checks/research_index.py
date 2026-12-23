"""Keeps the list of research notes by title generated from the notes, so an agent sees what was already measured
without opening every note: `write` or `check`."""

from generated import ROOT, WRITE_COMMAND, keep_generated

RESEARCH = ROOT / "docs/research"
INDEX = RESEARCH / "_index.md"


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
    keep_generated(INDEX, research_index(), "the research notes as they are")
