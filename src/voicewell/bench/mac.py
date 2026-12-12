"""The Mac as the Bench sees it. Bench runs on one Mac take turns: two at once push the owner's 8 GB Mac into swap."""

import contextlib
import fcntl
import itertools
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from voicewell.clock import Clock
from voicewell.home_shelf import HomeShelf


@dataclass(frozen=True)
class Mac:
    """`bench_folder` is shared by every checkout on the Mac: runs keep their Reports and take turns there, each
    Hearings remaking claims its Home shelf folder's name there, and the Mac keeps its copies of Test clip sets in
    `local_copies` and its AMI download in `ami_folder`."""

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
    def ami_folder(self) -> Path:
        """Where the Mac keeps the Source meetings it fetched from AMI."""
        return self.bench_folder / "ami"

    @contextlib.contextmanager
    def turn(self, whose: str, started: str) -> Iterator[None]:
        """Holds the Mac's one turn, shared by every checkout, for the block, first printing whose run it waits for. A
        turn ends however its run does, even if killed; which waiting run goes next is not promised."""
        lock = self.bench_folder / "turn.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        with lock.open("a+") as held:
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
            held.write(f"{whose}'s run, started {started}")
            held.flush()
            yield


def claimed_folder(folder: Path, started: datetime, branch: str) -> Path:
    """Makes and returns a run's or a Hearings remaking's own new folder in `folder`, named for when it started and its branch,
    then `-2`, `-3`, … if that name is taken. No two claims get one folder, even at the same moment."""
    named = f"{started:%Y-%m-%d-%H%M%S}-{branch.replace('/', '-')}"
    folder.mkdir(parents=True, exist_ok=True)
    for number in itertools.count(1):
        claimed = folder / (named if number == 1 else f"{named}-{number}")
        # Making a folder fails if it exists, so a name another claim took is never taken twice.
        with contextlib.suppress(FileExistsError):
            claimed.mkdir()
            return claimed
    raise AssertionError("unreachable: itertools.count never ends")


def when_said(ran_at: datetime) -> str:
    """As "2 December 2026 at 14:05 UTC"."""
    return f"{ran_at.day} {ran_at:%B %Y at %H:%M} UTC"
