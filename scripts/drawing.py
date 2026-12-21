"""The Drawing as the Harness leaves it, in phone_page/shots, read from its index: each file by its name there, what it
is, the name a person knows it by, and the Scene and taps that led there. `drawing.py whole <tree>` exits 0 only when
the Drawing there is a whole one of that tree."""

import json
import sys
from dataclasses import dataclass
from pathlib import Path

# Where the Harness leaves the Drawing, from the checkout's root.
SHOTS = Path("phone_page/shots")


@dataclass(frozen=True)
class Drawn:
    """One file of a Drawing: a picture, a Motion report or a contact sheet's page, by its name in the Drawing's folder."""

    folder: Path
    file: str
    kind: str
    name: str
    scene: str | None
    taps: tuple[str, ...]

    @property
    def path(self) -> Path:
        return self.folder / self.file

    @property
    def is_picture(self) -> bool:
        return self.path.suffix == ".png"

    @property
    def shows_the_page(self) -> bool:
        """A Shot or Filmstrip, which name the same picture of the page in any tree; not a contact sheet."""
        return self.kind in ("Shot", "Filmstrip", "loop's Filmstrip")


def drawn(folder: Path = SHOTS) -> list[Drawn]:
    """Every file of the Drawing in `folder`, as its index lists it; none where there is no Drawing."""
    index = folder / "index.json"
    if not index.exists():
        return []
    return [
        Drawn(folder, entry["file"], entry["kind"], entry["name"], entry["scene"], tuple(entry["taps"]))
        for entry in json.loads(index.read_text())["files"]
    ]


def whole_drawing_of(tree: str, folder: Path = SHOTS) -> bool:
    """Whether `folder` holds a Drawing of every Scene, made from `tree` with nothing uncommitted."""
    index = folder / "index.json"
    made = json.loads(index.read_text()) if index.exists() else {}
    return made.get("tree") == tree and made.get("partial") is False


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["whole", tree]:
            sys.exit(0 if whole_drawing_of(tree) else 1)
        case _:
            sys.exit("Usage: drawing.py whole <tree>")
