"""The Surroundings port: what a Bench run or a Quick look finds around it as its command starts one on the Mac, the
checkout and branch it runs on, git's and GitHub's answers and the owner at the keyboard (ADR 39). Its adapter and its
fake sit beside it. It lives in the Bench, its only user."""

from collections.abc import Collection, Sequence
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Protocol

__all__ = ["Surroundings"]


class Surroundings(Protocol):
    """Where a Bench run starts: the checkout it runs in, `checkout`, on the branch named `branch`; how a side's
    `bench-side` starts in a checkout, `bench_side`, with each ask's arguments after it; `builds`, what the Listener
    that makes its Recorded hearings hears with; and, found as it starts, the open branches, main's latest commit and
    the owner's answer."""

    @property
    def checkout(self) -> Path: ...
    @property
    def branch(self) -> str: ...
    @property
    def bench_side(self) -> Sequence[str]: ...
    @property
    def builds(self) -> tuple[str, ...]: ...

    def open_branches(self) -> Collection[str]:
        """The branches open on GitHub, main among them, whose hearing versions a run keeps (spec #58)."""
        ...

    def mains_latest_commit(self) -> AbstractContextManager[Path]:
        """A clean checkout of main's latest commit on GitHub, kept out of every branch and removed once used."""
        ...

    def owner_types_yes(self, question: str) -> bool:
        """Puts `question` to the owner and answers whether they typed yes; no when no one is there to type it."""
        ...
