"""Run by Claude Code before an agent's shell command: refuses a `gh` write to an issue, pull request or comment, its text
and any body file it names, citing a local picture, one in this checkout or its Drawing or by an absolute path, without
showing it, as the owner can't open a path on another checkout. A picture is shown attached with `--attach`, or by the
address `scripts/shoot --publish` printed for it."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from drawing import SHOTS
from publish_pictures import address

_WRITES = re.compile(r"\bgh\s+(?:(?:issue|pr)\s+(?:create|comment|edit)\b|api\b.*?\b(?:issues|pulls|graphql)\b)", re.S)
_BODY_FILES = re.compile(r"""(?:--body-file|-F|--field|--input)(?:\s+|=)(?:\w+=@)?(?:"([^"]+)"|'([^']+)'|(\S+))""")
_ATTACHED = re.compile(r"""--attach(?:\s+|=)(?:"([^"]+)"|'([^']+)'|(\S+))""")
_ADDRESSES = re.compile(r"https?://\S+")
_LOCAL_PICTURES = re.compile(r"[\w.~/-]*\.(?:png|jpe?g|gif|webp|avif|svg)\b", re.IGNORECASE)


def main() -> None:
    asked = json.load(sys.stdin)
    command = asked.get("tool_input", {}).get("command", "")
    if not _WRITES.search(command):
        return
    os.chdir(asked.get("cwd", "."))
    text = "\n".join([command, *(_read("".join(named)) for named in _BODY_FILES.findall(command))])
    attached = {Path("".join(named).partition("#")[0]).expanduser().resolve() for named in _ATTACHED.findall(command)}
    for cited in _LOCAL_PICTURES.findall(_ADDRESSES.sub("", text)):
        if not _shown(cited, text, attached):
            print(
                f"This issue or pull request cites {cited} by a local path, which no one else can open, and doesn't"
                " show it. Publish it with `scripts/shoot --publish <picture...>` and put the Markdown it prints in"
                " the text, or attach it with gh's `--attach <path>`, so the picture shows inline.",
                file=sys.stderr,
            )
            sys.exit(2)


def _read(named: str) -> str:
    """A body file's text, or none when it's standard input (already in the command) or can't be read."""
    return Path(named).read_text(errors="replace") if named != "-" and Path(named).is_file() else ""


def _shown(cited: str, text: str, attached: set[Path]) -> bool:
    """Whether the picture a cited path names is attached or embedded; a name that is no local picture, such as a file
    the page is served, needs no showing."""
    top = Path(
        subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False
        ).stdout.strip()
    )
    named = Path(cited).expanduser()
    picture = next((path for path in (named, top / named, top / SHOTS / named) if path.is_file()), None)
    if picture is None:
        return not named.is_absolute()
    published = address(picture)
    return picture.resolve() in attached or (published is not None and published in text)


if __name__ == "__main__":
    main()
