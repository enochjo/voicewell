"""The Mac as the Bench sees it. Bench runs on one machine take turns (#117, ADR 142): two at once push the owner's
8 GB Mac into swap."""

import contextlib
import fcntl
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from voicewell.clock import Clock
from voicewell.home_shelf import HomeShelf

# Where in the Bench folder runs keep their Reports.
RUNS = "runs"


@dataclass(frozen=True)
class Mac:
    """`bench_folder` is shared by every checkout on the Mac: runs keep their Reports and take turns there, and the
    Mac keeps its copies of Test clip sets in `local_copies` and its AMI download in `ami`."""

    shelf: HomeShelf
    bench_folder: Path
    local_copies: Path
    clock: Clock

    @classmethod
    def in_folder(cls, shelf: HomeShelf, bench_folder: Path, clock: Clock) -> "Mac":
        """The Mac whose copies of Test clip sets are kept in its Bench folder."""
        local_copies = bench_folder / "test-clip-sets"
        local_copies.mkdir(parents=True, exist_ok=True)
        return cls(shelf, bench_folder, local_copies, clock)

    @property
    def ami(self) -> Path:
        """Where the Mac keeps the Source meetings it fetched from AMI."""
        return self.bench_folder / "ami"

    def run_folder(self, started: datetime, branch: str) -> Path:
        """Where a Bench run keeps its Report."""
        return folder_named(self.bench_folder / RUNS, started, branch)

    def turn(self, whose: str, started: str) -> "TurnToPlay":
        """A run's turn, taken in the lock every checkout on this Mac shares."""
        return TurnToPlay(self.bench_folder / "turn.lock", whose, started)


def folder_named(folder: Path, started: datetime, branch: str) -> Path:
    """A run's or a remake's own folder in `folder`, named for when it started and its branch."""
    return folder / f"{started:%Y-%m-%d-%H%M%S}-{branch.replace('/', '-')}"


def when_said(ran_at: datetime) -> str:
    """As "2 December 2026 at 14:05 UTC"."""
    return f"{ran_at.day} {ran_at:%B %Y at %H:%M} UTC"


@dataclass(frozen=True)
class TurnToPlay:
    """`whose` is the run's branch and `started` a time as a person reads it; `lock` is shared by every checkout."""

    lock: Path
    whose: str
    started: str


@contextlib.contextmanager
def taking(turn: TurnToPlay) -> Iterator[None]:
    """Holds the turn for the block, after printing whose run it waits for, if any. A turn ends however its run does,
    even when its process is killed; among several waiting runs, which plays next is not promised."""
    turn.lock.parent.mkdir(parents=True, exist_ok=True)
    with turn.lock.open("a+") as held:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            held.seek(0)
            print(
                f"Waiting for {held.read() or 'a run just starting'}, to end; this run then plays by itself.",
                flush=True,
            )
            fcntl.flock(held, fcntl.LOCK_EX)
        held.truncate(0)
        held.write(f"{turn.whose}'s run, started {turn.started}")
        held.flush()
        yield
