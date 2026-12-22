"""The Drawing as the Harness leaves it, in phone_page/shots. `drawing.py whole <tree>` exits 0 only when the Drawing
there is a whole one of that tree, as its index says."""

import json
import sys
from pathlib import Path

# Where the Harness leaves the Drawing, from the checkout's root.
SHOTS = Path("phone_page/shots")


def whole_drawing_of(tree: str, folder: Path = SHOTS) -> bool:
    """Whether `folder` holds a Drawing of every Screen, made from `tree` with nothing uncommitted."""
    index = folder / "index.json"
    made = json.loads(index.read_text()) if index.exists() else {}
    return made.get("tree") == tree and made.get("partial") is False


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["whole", tree]:
            sys.exit(0 if whole_drawing_of(tree) else 1)
        case _:
            sys.exit("Usage: drawing.py whole <tree>")
