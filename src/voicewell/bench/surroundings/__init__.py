"""The Surroundings port: what a Bench run or a Quick look finds around it as its command starts one on the Mac, the
branch it runs on and the sides it plays, git's and GitHub's answers and the owner at the keyboard (ADR 39). Its
adapter and its fake sit beside it. It lives in the Bench, its only user."""

from collections.abc import Collection
from contextlib import AbstractContextManager
from typing import Protocol

from voicewell.bench.replaying import Side

__all__ = ["Surroundings"]


class Surroundings(Protocol):
    """Where a Bench run starts: on the branch named `branch`; and, found as it starts, this run's side, main's latest
    commit as a side, the open branches and the owner's answer."""

    @property
    def branch(self) -> str: ...

    def this_runs_side(self) -> Side:
        """This run's own side, named for its branch: the code of the checkout the run starts in, read whole as it is
        handed out, at the start of the run."""
        ...

    def mains_latest(self) -> AbstractContextManager[Side]:
        """Main's side, named "main", played by the code of main's latest commit on GitHub, kept out of every branch
        and given up once played."""
        ...

    def open_branches(self) -> Collection[str]:
        """The branches open on GitHub, main among them, whose hearing versions a run keeps (spec #58)."""
        ...

    def owner_types_yes(self, question: str) -> bool:
        """Puts `question` to the owner and answers whether they typed yes; no when no one is there to type it."""
        ...
