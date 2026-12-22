"""Throwaway checkouts the tooling's tests run its commands in: each a clone of this one as it stands, uncommitted
changes included, committed on main, whose remote is a bare repository beside it. Each borrows this checkout's
libraries, so it is small enough to delete at once, and no command run in it changes them."""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from project_settings import ROOT, SEAM_TEST


@dataclass(frozen=True)
class ThrowawayCheckout:
    """One clone, at `path`."""

    path: Path

    def run(self, *command: str, **settings: str) -> subprocess.CompletedProcess[str]:
        """Runs a command here as an agent would, with these settings of its environment changed."""
        return subprocess.run(
            command, cwd=self.path, env=self._environment(settings), capture_output=True, text=True, check=False
        )

    def git(self, *arguments: str) -> str:
        return subprocess.run(
            ["git", *arguments], cwd=self.path, capture_output=True, text=True, check=True
        ).stdout.strip()

    def commit(self, message: str) -> None:
        """Commits everything as it stands, as a stand-in author."""
        self.git("add", "--all")
        author = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
        self.git(*author, "commit", "--quiet", "--allow-empty", "--message", message)

    def write(self, path: str, text: str) -> None:
        (self.path / path).parent.mkdir(parents=True, exist_ok=True)
        (self.path / path).write_text(text)

    def append(self, path: str, text: str) -> None:
        with (self.path / path).open("a") as file:
            file.write(text)

    def replace(self, path: str, old: str, new: str) -> None:
        """Replaces the first `old` in a file, which must hold it."""
        text = (self.path / path).read_text()
        assert old in text, f"{path} no longer holds {old!r}"
        (self.path / path).write_text(text.replace(old, new, 1))

    def keep_only_seams(self, *kept: str) -> None:
        """Deletes every test file but these, so the Tests are only these seams."""
        for path in self.git("ls-files", "--cached", "--others", "--exclude-standard").splitlines():
            if path not in kept and SEAM_TEST.search(path):
                (self.path / path).unlink()

    def worktree(self, name: str) -> "ThrowawayCheckout":
        """Another worktree of the same repository, on the same commit."""
        other = self.path.parent / name
        self.git("worktree", "add", "--quiet", "--detach", str(other))
        _borrow_libraries(other)
        return ThrowawayCheckout(other)

    def _environment(self, settings: dict[str, str]) -> dict[str, str]:
        # A run of the tests' own must not count as a part of the run testing it, nor wait for its memory.
        ours = {"VIRTUAL_ENV", "VOICEWELL_RUN", "VOICEWELL_WAITS", "VOICEWELL_WAITS_IN", "VOICEWELL_DRAWING_SCREENS"}
        return {
            **{name: value for name, value in os.environ.items() if name not in ours},
            "VOICEWELL_MEMORY_LEDGER": str(self.path.parent / "memory-ledger"),
            # The borrowed libraries match the lock files already, and must not be pointed at this checkout's source.
            "VOICEWELL_LIBRARIES_MATCHED": str(self.path.resolve()),
            "UV_NO_SYNC": "1",
            **settings,
        }


def throwaway_checkout(folder: Path) -> ThrowawayCheckout:
    """A new clone, in `folder`, with its remote beside it."""
    path, remote = folder / "voicewell", folder / "remote.git"
    folder.mkdir(parents=True, exist_ok=True)
    # Its history is read from this checkout's, not copied.
    subprocess.run(["git", "clone", "--quiet", "--shared", "--no-checkout", str(ROOT), str(path)], check=True)
    checkout = ThrowawayCheckout(path)
    checkout.git("checkout", "--quiet", "-B", "main")
    checkout.git("rm", "-r", "--quiet", "--cached", "--ignore-unmatch", ".")
    listed = ["git", "ls-files", "--cached", "--others", "--exclude-standard"]
    for kept in subprocess.run(listed, cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines():
        if (ROOT / kept).is_file():
            (path / kept).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / kept, path / kept)
    with (path / ".git/info/exclude").open("a") as excluded:
        excluded.write(".venv\n")
    checkout.commit("As it stands")
    subprocess.run(["git", "clone", "--quiet", "--bare", "--shared", str(path), str(remote)], check=True)
    checkout.git("remote", "set-url", "origin", str(remote))
    checkout.git("fetch", "--quiet", "--prune")
    checkout.git("config", "core.hooksPath", "scripts/git-hooks")
    _borrow_libraries(path)
    return checkout


def _borrow_libraries(checkout: Path) -> None:
    (checkout / ".venv").symlink_to(sys.prefix)
    # A folder of its own, as a linked node_modules is refused, holding a link to each library.
    for library in (ROOT / "node_modules").iterdir():
        scope = [library] if not library.name.startswith("@") else library.iterdir()
        for each in scope:
            borrowed = checkout / each.relative_to(ROOT)
            borrowed.parent.mkdir(parents=True, exist_ok=True)
            # The workspace's own programs are links already, copied so they lead to this checkout's.
            borrowed.symlink_to(os.readlink(each) if each.is_symlink() else each)
