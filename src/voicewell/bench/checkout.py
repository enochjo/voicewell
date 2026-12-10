"""The checkout a Bench command runs in, whose code alone it plays (spec #433)."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

# The checkout this code runs from, which a Bench command on the Mac plays.
THIS_CHECKOUT = Path(__file__).parents[3]


@dataclass(frozen=True)
class CheckedOut:
    """What a checkout holds at one moment: its branch, its commit, and whether anything is changed but uncommitted."""

    branch: str
    commit: str
    uncommitted_changes: bool


@dataclass(frozen=True)
class Checkout:
    """A checkout of this code, in `folder`."""

    folder: Path

    def code(self) -> Mapping[str, bytes]:
        """What a GPU remaking Recorded hearings runs, each file by its path in the checkout."""
        files = {name: (self.folder / name).read_bytes() for name in ("pyproject.toml", "uv.lock")}
        for path in (self.folder / "src").rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                files[str(path.relative_to(self.folder))] = path.read_bytes()
        return files
