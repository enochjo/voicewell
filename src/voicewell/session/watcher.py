"""The one port to whoever watches a session, as the Benchmark does. Each module tells it what happens there as it happens,
in records of its own that hold facts alone; whoever watches says them in words, and times them."""

from typing import Protocol


class Watcher(Protocol):
    """Whoever watches one session."""

    @property
    def keeps(self) -> bool:
        """Whether anything told is kept. Work done only to tell something is done only then."""
        ...

    def saw(self, event: object) -> None:
        """`event` happened just now. Its class says what: one of those the session's modules define."""
        ...


class _Nobody:
    keeps = False

    def saw(self, event: object) -> None:
        pass


# Who watches a real session, so that watching never slows or changes it.
NOBODY: Watcher = _Nobody()
