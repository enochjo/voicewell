"""The Surroundings port: what a Bench run or a Quick look finds around it as its command starts one on the Mac, the
branch it runs on and the sides it plays, and git's and GitHub's answers (ADR 150).
It hands Sides main's code beside a branch, as Sides' `MainsCode` asks, the part of this port Sides declares, as it
is the only part Sides uses. Its adapter and its fake sit beside it. It lives in the Bench, its only user."""

from collections.abc import Collection, Sequence
from typing import Protocol

from voicewell.bench.replaying import MainsCode, Side

__all__ = ["Surroundings"]


class Surroundings(MainsCode, Protocol):
    """Where a Bench run starts: on the branch named `branch`; and, found as it starts, this run's side, main's latest
    commit as a side, the commits main has gained since main's newest result, and the open branches."""

    @property
    def branch(self) -> str: ...

    def this_runs_side(self) -> Side:
        """This run's own side, named for its branch: the code of the checkout the run starts in, read whole as it is
        handed out, at the start of the run."""
        ...

    def mains_commits_since(self, commit: str) -> Sequence[str] | None:
        """The title of each commit main's latest commit on GitHub has gained since the commit named `commit`, newest
        first, none when it is that commit; None when main's history doesn't hold it."""
        ...

    def open_branches(self) -> Collection[str]:
        """The branches open on GitHub, main among them, whose hearing versions a run keeps (spec #58)."""
        ...
