import os
import re
import subprocess
import sys
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from pathlib import Path

from voicewell.shared.wire import read_answer

_WRITES = re.compile(
    r"\bgh\s+(?:(?:issue|pr)\s+(?:create|comment|edit)\b|api\b.*?\b(?:issues|pulls|graphql)\b)", re.DOTALL
)
_BODY_FILES = re.compile(r"""(?:--body-file|-F|--field|--input)(?:\s+|=)(?:\w+=@)?(?:"([^"]+)"|'([^']+)'|(\S+))""")
_ATTACHED = re.compile(r"""--attach(?:\s+|=)(?:"([^"]+)"|'([^']+)'|(\S+))""")
_ADDRESSES = re.compile(r"https?://\S+")
_LOCAL_PICTURES = re.compile(r"[\w.~/-]*\.(?:png|jpe?g|gif|webp|avif|svg)\b", re.IGNORECASE)


@dataclass(frozen=True)
class _CommandAsked:
    command: str | None


@dataclass(frozen=True)
class _Asked:
    tool_input: _CommandAsked
    cwd: str | None


def main() -> None:
    asked = read_answer(sys.stdin.read(), _Asked)
    command = asked.tool_input.command
    if command is None or not _WRITES.search(command):
        return
    if asked.cwd is not None:
        os.chdir(asked.cwd)
    text = "\n".join([command, *(_read("".join(named)) for named in _BODY_FILES.findall(command))])
    attached = {Path("".join(named).partition("#")[0]).expanduser().resolve() for named in _ATTACHED.findall(command)}
    for cited in _LOCAL_PICTURES.findall(_ADDRESSES.sub("", text)):
        if not _shown(cited, attached):
            print(
                f"This issue or pull request cites {cited} by a local path, which no one else can open, and doesn't"
                " show it. Attach it with gh's `--attach <path>`, so the picture shows inline.",
                file=sys.stderr,
            )
            sys.exit(2)


def _read(named: str) -> str:
    return Path(named).read_text(encoding="utf-8", errors="replace") if named != "-" and Path(named).is_file() else ""


def _shown(cited: str, attached: AbstractSet[Path]) -> bool:
    top = Path(
        subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False
        ).stdout.strip()
    )
    named = Path(cited).expanduser()
    if at := next((path for path in (named, top / named) if path.is_file()), None):
        return at.resolve() in attached
    if named.is_absolute():
        return False
    pictured = (top / "phone_page/pictures").rglob(named.name)
    ending_so = [path for path in pictured if path.parts[-len(named.parts) :] == named.parts]
    return not ending_so or any(picture.resolve() in attached for picture in ending_so)


if __name__ == "__main__":
    main()
