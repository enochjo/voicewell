"""Prints the Markdown that shows, before and after, every Shot and Filmstrip that differs between the Drawings of a
ref's tree and this clean checkout's, publishing both. Run by scripts/shoot --compare <ref>, as `compare_drawings.py
<ref> <where the ref's tree's Drawing is kept> <where this tree's is kept>`: a tree with none kept is drawn first, the
ref's in a worktree made for it. This tree's Drawing is left in phone_page/shots."""

import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from drawing import Drawn, drawn
from publish_pictures import shown


def main() -> None:
    if len(sys.argv) != 4:
        sys.exit("Name one ref to compare this tree's Drawing with: scripts/shoot --compare <ref>.")
    ref, before_kept, after_kept = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if _git("status", "--porcelain"):
        sys.exit("Commit first: --compare compares committed trees, and this checkout has uncommitted changes.")
    before = _pictures(_kept(before_kept, lambda: _drawn_in_a_worktree(ref)))
    # Drawn here, or put back from where it is kept, so this tree's Drawing is what phone_page/shots holds after.
    _drawn(Path.cwd())
    after = _pictures(_kept(after_kept, lambda: None))

    changed = sorted(
        (
            picture
            for picture in before.keys() | after.keys()
            if _contents(before.get(picture)) != _contents(after.get(picture))
        ),
        key=lambda picture: (before.get(picture) or after[picture]).file,
    )
    # A pipe would end the table's cell.
    shown_before = {
        picture: shown(before[picture].path, picture[1]).replace("|", r"\|") for picture in changed if picture in before
    }
    shown_after = {
        picture: shown(after[picture].path, picture[1]).replace("|", r"\|") for picture in changed if picture in after
    }

    print(f"{len(changed)} Shots and Filmstrips changed from {ref} to this tree.")
    for picture in changed:
        about = before.get(picture) or after[picture]
        taps = f", after tapping {', '.join(about.taps)}" if about.taps else ""
        print(f"\n#### {about.name}\n\n{about.kind} of {about.scene}{taps}\n")
        print("| Before | After |\n| --- | --- |")
        print(f"| {shown_before.get(picture, 'none')} | {shown_after.get(picture, 'none')} |")


def _kept(drawing: Path, draw: Callable[[], None]) -> Path:
    """The tree's kept Drawing, drawing it first if none is."""
    if not drawing.is_dir():
        draw()
    if not drawing.is_dir():
        sys.exit(f"The Drawing kept at {drawing} didn't pass, so it can't be compared; its run's output is above.")
    return drawing


def _drawn(checkout: Path) -> None:
    """Draws the checkout's tree, or puts its kept Drawing back; its output goes to stderr, leaving stdout the Markdown."""
    subprocess.run(["scripts/shoot"], cwd=checkout, stdout=sys.stderr, check=False)


def _drawn_in_a_worktree(ref: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        worktree = Path(folder) / "voicewell"
        _git("worktree", "add", "--quiet", "--detach", str(worktree), ref)
        try:
            _drawn(worktree)
        finally:
            _git("worktree", "remove", "--force", str(worktree))


def _pictures(drawing: Path) -> dict[tuple[str, str], Drawn]:
    """The Drawing's Shots and Filmstrips, each by its kind and readable name, which name the same picture in any tree."""
    return {(one.kind, one.name): one for one in drawn(drawing) if one.shows_the_page}


def _contents(picture: Drawn | None) -> bytes | None:
    return picture.path.read_bytes() if picture else None


def _git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], capture_output=True, text=True, check=True).stdout.strip()


if __name__ == "__main__":
    main()
