"""The Mac as the Bench sees it. Readings on one Mac take turns: two at once push the owner's 8 GB Mac into swap."""

import contextlib
import fcntl
import itertools
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from voicewell.clock import Clock
from voicewell.home_shelf import HomeShelf


@dataclass(frozen=True)
class Mac:
    """`bench_folder` is shared by every checkout on the Mac: plans and runs are kept there, readings take turns
    there, and the Mac keeps its copies of Test clip sets and Recorded hearings, its remembered decoding,
    Haiku's remembered replies and Meaning scores, there."""

    shelf: HomeShelf
    bench_folder: Path
    clock: Clock

    @property
    def local_copies(self) -> Path:
        """Where the Mac keeps its copies of Test clip sets."""
        return self.bench_folder / "test-clip-sets"

    @property
    def recorded_hearings(self) -> Path:
        """Where the Mac keeps its copies of Recorded hearings."""
        return self.bench_folder / "recorded-hearings"

    @property
    def remembered_decoding(self) -> Path:
        """The file the Mac remembers word decoding in."""
        return self.bench_folder / "remembered-decoding.sqlite"

    @property
    def remembered_replies(self) -> Path:
        """The file the Mac remembers Haiku's replies in: to Translation asks, guesses and guesses put into words."""
        return self.bench_folder / "remembered-replies.sqlite"

    @property
    def remembered_scores(self) -> Path:
        """The file the Mac remembers Meaning scores in."""
        return self.bench_folder / "remembered-scores.sqlite"

    @contextlib.contextmanager
    def turn(self, whose: str) -> Iterator[None]:
        """Holds the Mac's one turn, shared by every checkout, for the block, first printing whose reading it waits
        for. A turn ends however its reading does, even if killed; which waiting reading goes next is not promised."""
        lock = self.bench_folder / "turn.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        with lock.open("a+") as held:
            try:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                held.seek(0)
                print(f"Waiting for {held.read() or 'a reading just starting'} to end.", flush=True)
                fcntl.flock(held, fcntl.LOCK_EX)
            held.truncate(0)
            held.write(f"the reading of {whose}")
            held.flush()
            yield

    @property
    def runs(self) -> Path:
        """Where every reading's run folder is kept."""
        return self.bench_folder / "runs"

    def new_folder(self, within: Path, named: str) -> Path:
        """Makes and returns a new folder in `within`, named `named`, then `-2`, `-3`, … if that name is taken. No two
        callers get one folder, even at the same instant."""
        within.mkdir(parents=True, exist_ok=True)
        for number in itertools.count(1):
            claimed = within / (named if number == 1 else f"{named}-{number}")
            # Making a folder fails if it exists, so a name another run took is never taken twice.
            with contextlib.suppress(FileExistsError):
                claimed.mkdir()
                return claimed
        raise AssertionError("unreachable: itertools.count never ends")
