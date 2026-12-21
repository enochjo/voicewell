"""Publishes pictures of the Drawing, each named as its index names it, to the repository gh works on as private
attachments, which show only to those who can read it, and prints the Markdown that shows each inline in an issue or
pull request. A picture is uploaded once, whichever worktree publishes it. Run as scripts/shoot --publish."""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from drawing import SHOTS, drawn

# The one kind of picture the Drawing holds, and GitHub takes.
PNG = "image/png"


def main() -> None:
    named = sys.argv[1:]
    if not named:
        sys.exit(f"Name each picture to publish as {SHOTS}/index.json names it.")
    files = drawn()
    pictures = []
    for name in named:
        found = [one for one in files if name in (one.file, one.name, str(one.path))]
        if not found:
            print(f"{name} isn't in the Drawing's index, {SHOTS}/index.json.", file=sys.stderr)
            sys.exit(2)
        if not found[0].is_picture:
            print(f"{name} isn't a picture; quote what it says instead.", file=sys.stderr)
            sys.exit(2)
        pictures.append(found[0])
    for picture in pictures:
        print(shown(picture.path, picture.name))


def shown(picture: Path, name: str) -> str:
    """The Markdown that shows this picture inline, by `name`, publishing it unless it was published before."""
    label = re.sub(r"([\[\]])", r"\\\1", name)
    return f"![{label}]({address(picture) or _uploaded(picture)})"


def address(picture: Path) -> str | None:
    """Where this picture's content was published from any worktree, if it was."""
    return _record().get(_content(picture))


def _uploaded(picture: Path) -> str:
    repository = _gh("api", "repos/{owner}/{repo}", "--jq", ".id")
    uploaded = _gh(
        "api",
        "-X",
        "POST",
        "https://uploads.github.com/user-attachments/assets"
        f"?content_type={PNG.replace('/', '%2F')}&name={picture.name}&repository_id={repository}",
        "-H",
        f"Content-Type: {PNG}",
        "--input",
        str(picture),
    )
    published: str = json.loads(uploaded)["url"]
    # Read again just before writing, as another worktree may have published meanwhile.
    record = _record() | {_content(picture): published}
    with tempfile.NamedTemporaryFile("w", dir=_record_file().parent, delete=False) as written:
        json.dump(record, written, indent=1)
    os.replace(written.name, _record_file())
    return published


def _record_file() -> Path:
    shared = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True, check=True
    )
    return Path(shared.stdout.strip()) / "voicewell-pictures-published.json"


def _record() -> dict[str, str]:
    return json.loads(_record_file().read_text()) if _record_file().exists() else {}


def _content(picture: Path) -> str:
    return hashlib.sha256(picture.read_bytes()).hexdigest()


def _gh(*arguments: str) -> str:
    ran = subprocess.run(["gh", *arguments], capture_output=True, text=True, check=False)
    if ran.returncode != 0:
        sys.exit(f"GitHub didn't take the picture; gh said:\n{ran.stderr.strip()}")
    return ran.stdout.strip()


if __name__ == "__main__":
    main()
