"""The stale instructions' check: fails, naming the document and the command, when a document agents follow names a
command in scripts/ that doesn't exist. Those documents are CLAUDE.md, the Markdown files it names and theirs in turn,
and every kept file in scripts/ but the tooling's test, which makes the commands it names. Run by scripts/check."""

import re
import subprocess
import sys
from pathlib import Path

from project_settings import ROOT

# Ends on a letter, digit or dash, so a sentence's closing full stop isn't read as part of the name.
COMMAND = re.compile(r"\bscripts/[\w./-]*[\w-]")
MARKDOWN = re.compile(r"[\w./-]+\.md\b")


def followed_documents() -> list[Path]:
    """CLAUDE.md and every Markdown file reached from it; a name that isn't a file here is an example, not a document."""
    reached = [ROOT / "CLAUDE.md"]
    for document in reached:
        for name in MARKDOWN.findall(document.read_text()):
            for named in (ROOT / name, document.parent / name):
                if named.is_file() and named.resolve() not in {path.resolve() for path in reached}:
                    reached.append(named)
    return reached


def scripts() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "scripts"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    # A kept file deleted but not yet committed is still listed.
    return [
        ROOT / path
        for path in listed.splitlines()
        if (ROOT / path).is_file() and not Path(path).name.startswith("test_")
    ]


def check_named_commands() -> int:
    missing = [
        (document, command)
        for document in [*followed_documents(), *scripts()]
        for command in dict.fromkeys(COMMAND.findall(document.read_text(errors="replace")))
        if not (ROOT / command).exists()
    ]
    for document, command in missing:
        print(f"{document.relative_to(ROOT).as_posix()} names {command}, which doesn't exist.")
    if missing:
        print("The documents agents follow name only commands that exist: name the command that does this job now.")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(check_named_commands())
