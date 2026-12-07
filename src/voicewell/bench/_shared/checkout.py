"""The checkout a Bench command runs in, whose code alone it plays (spec #433)."""

import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from voicewell.hearing.candidates import Candidate

# The checkout this code runs from, which a Bench command on the Mac plays.
THIS_CHECKOUT = Path(__file__).parents[4]


@dataclass(frozen=True)
class CheckedOut:
    branch: str
    commit: str
    uncommitted_changes: bool


@dataclass(frozen=True)
class Checkout:
    """`builds` gives the Listener's model builds for each candidate build (spec #531)."""

    folder: Path
    builds: Callable[[Candidate], tuple[str, ...]]

    def checked_out(self) -> CheckedOut:
        """What this checkout holds now, as git says it."""
        return CheckedOut(
            self._git("rev-parse", "--abbrev-ref", "HEAD"),
            self._git("rev-parse", "HEAD"),
            bool(self._git("status", "--porcelain")),
        )

    def code(self) -> Mapping[str, bytes]:
        """What a GPU remaking Recorded hearings runs, each file by its path in the checkout."""
        files = {name: (self.folder / name).read_bytes() for name in ("pyproject.toml", "uv.lock")}
        for path in (self.folder / "src").rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                files[str(path.relative_to(self.folder))] = path.read_bytes()
        return files

    def _git(self, *arguments: str) -> str:
        """What git prints for `arguments` in this checkout."""
        return subprocess.run(
            ["git", *arguments], cwd=self.folder, capture_output=True, text=True, check=True
        ).stdout.strip()
