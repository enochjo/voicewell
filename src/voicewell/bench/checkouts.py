"""The code before a change and after it: "before" is where the working copy's branch split off main, or main's last
commit on main, and "after" is the working copy as it is, unsaved edits included."""

import io
import os
import subprocess
import tarfile
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.stopped import Stopped

_MAIN = "main"
# The Bench's own copy of the "before" code, kept in the Mac's Bench folder and checked out again for each reading.
_BEFORE_CODE = "before-code"


@dataclass(frozen=True)
class Checkouts:
    """The `working_copy` a reading was asked from, and `plays`, which runs the Bench's side command, as scripts/bench
    is given it, with the code checked out in a folder."""

    working_copy: Path
    plays: Callable[[Path, Sequence[str]], None]

    def before(self) -> str:
        """The commit "before" is. Raises Stopped when the working copy holds the same code."""
        on = _git(self.working_copy, "rev-parse", "--abbrev-ref", "HEAD")
        if on == _MAIN:
            commit = _git(self.working_copy, "rev-parse", "HEAD")
        else:
            # A branch splits off main as the remote has it, which a checkout's own main may lag.
            remote = f"origin/{_MAIN}"
            known = subprocess.run(
                ["git", "rev-parse", "--verify", "--quiet", remote], cwd=self.working_copy, capture_output=True
            )
            commit = _git(self.working_copy, "merge-base", "HEAD", remote if known.returncode == 0 else _MAIN)
        if _git(self.working_copy, "rev-parse", f"{commit}^{{tree}}") == self._as_it_is():
            raise Stopped(f"Before and after are the same code, {commit[:7]}, so there is nothing to compare.")
        return commit

    def holds(self, commit: str, file: Path) -> bool:
        """Whether the code at `commit` holds `file`, a file of this checkout, where this checkout keeps it."""
        kept_at = _git(file.parent, "rev-parse", "--show-prefix") + file.name
        return (
            subprocess.run(
                ["git", "cat-file", "-e", f"{commit}:{kept_at}"], cwd=self.working_copy, capture_output=True
            ).returncode
            == 0
        )

    def folder_at(self, commit: str, folder: Path, into: Path) -> Path:
        """`folder`, a folder of this checkout, as the code at `commit` holds it, copied into `into`; where it would be
        if `commit` holds none of it."""
        kept_at = _git(folder, "rev-parse", "--show-prefix").rstrip("/")
        archived = subprocess.run(
            ["git", "archive", "--format=tar", commit, "--", kept_at],
            cwd=self.working_copy,
            capture_output=True,
        )
        # Git refuses to archive a folder the commit doesn't hold, which then holds nothing.
        if archived.returncode == 0:
            with tarfile.open(fileobj=io.BytesIO(archived.stdout)) as archive:
                archive.extractall(into, filter="data")
        return into / kept_at

    def before_code(self, bench_folder: Path, commit: str) -> Path:
        """The Bench's own copy of the code at `commit`, made the first time and checked out again after, so the working
        copy is never touched. Ignored files there, such as its installed libraries, are kept."""
        folder = bench_folder / _BEFORE_CODE
        if not (folder / ".git").exists():
            # A copy deleted by hand is still listed by git until pruned.
            _git(self.working_copy, "worktree", "prune")
            _git(self.working_copy, "worktree", "add", "--detach", "--force", str(folder), commit)
            return folder
        _git(folder, "checkout", "--detach", "--force", "--quiet", commit)
        _git(folder, "clean", "-d", "--force", "--quiet")
        return folder

    def _as_it_is(self) -> str:
        """The working copy's files as they would all be committed now: the name of their tree."""
        with tempfile.TemporaryDirectory() as scratch:
            # An index of its own, so the working copy's staged changes stay as they are.
            index = {**os.environ, "GIT_INDEX_FILE": str(Path(scratch) / "index")}
            _git(self.working_copy, "add", "--all", environment=index)
            return _git(self.working_copy, "write-tree", environment=index)


def _git(folder: Path, *arguments: str, environment: dict[str, str] | None = None) -> str:
    return subprocess.run(
        ["git", *arguments], cwd=folder, capture_output=True, text=True, check=True, env=environment
    ).stdout.strip()
