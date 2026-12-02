"""The Surroundings port's adapter: this checkout on the Mac, git, GitHub and whoever is at the Mac's keyboard."""

import contextlib
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

from voicewell.bench.replaying import CHECKOUT, PlayedInCheckout


# How a Bench run starts `bench-side` in a checkout, with that checkout's own Python project and lock file, and the
# Bench's settings this command was given.
_BENCH_SIDE = ("uv", "run", "--locked", "--quiet", "bench-side")


class OnThisMac:
    """Where the Bench command starts a run: this checkout, on the branch git names, finding open branches and main's
    latest commit on GitHub, and asking whoever is at this Mac's keyboard. Each side is played by its own checkout's
    `bench-side`, in a process of its own, as `PlayedInCheckout` plays one."""

    def __init__(self) -> None:
        self.branch = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()

    def this_runs_side(self) -> PlayedInCheckout:
        return PlayedInCheckout(self.branch, CHECKOUT, _BENCH_SIDE)

    def open_branches(self) -> set[str]:
        heads = subprocess.run(
            ["git", "ls-remote", "--heads", "origin"], capture_output=True, text=True, check=True
        ).stdout.split()
        return {head.removeprefix("refs/heads/") for head in heads if head.startswith("refs/heads/")}

    @contextlib.contextmanager
    def mains_latest(self) -> Iterator[PlayedInCheckout]:
        with tempfile.TemporaryDirectory() as checkouts:
            folder = Path(checkouts) / "main"
            subprocess.run(["git", "fetch", "--quiet", "origin", "main"], check=True)
            subprocess.run(["git", "worktree", "add", "--quiet", "--detach", str(folder), "origin/main"], check=True)
            try:
                yield PlayedInCheckout("main", folder, _BENCH_SIDE)
            finally:
                subprocess.run(["git", "worktree", "remove", "--force", str(folder)], check=True)

    @staticmethod
    def owner_types_yes(question: str) -> bool:
        """Puts `question` to whoever is at this Mac's keyboard and answers whether they typed yes; no when no one is,
        as when an agent runs the Bench. The Install trial asks it too, with no run's surroundings."""
        print(question)
        if not sys.stdin.isatty():
            print("No one is at the keyboard to type yes.")
            return False
        return input("Type yes to go ahead: ").strip().lower() == "yes"
