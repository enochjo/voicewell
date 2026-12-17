"""The Mac as the Benchmark sees it. Runs on one Mac take turns: two at once push the owner's 8 GB Mac into swap."""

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
    """`benchmark_folder` is shared by every checkout on the Mac: runs are kept there, take turns there, and the Mac
    keeps its copies of Test sets and Stored model outputs, with the training examples made from them, its remembered
    decoding, Haiku's remembered replies and Quality estimates, and who-spoke-when's cached hand-offs, there."""

    shelf: HomeShelf
    benchmark_folder: Path
    clock: Clock

    @property
    def local_copies(self) -> Path:
        """Where the Mac keeps its copies of Test sets."""
        return self.benchmark_folder / "test-sets"

    @property
    def stored_outputs(self) -> Path:
        """Where the Mac keeps its copies of Stored model outputs, and beside each Clip's the training examples made from
        them."""
        return self.benchmark_folder / "stored-model-outputs"

    @property
    def remembered_decoding(self) -> Path:
        """The file the Mac remembers word decoding in."""
        return self.benchmark_folder / "remembered-decoding.sqlite"

    @property
    def remembered_replies(self) -> Path:
        """The file the Mac remembers Haiku's replies in: to Translation requests, guesses and guesses put into words."""
        return self.benchmark_folder / "remembered-replies.sqlite"

    @property
    def remembered_estimates(self) -> Path:
        """The file the Mac remembers Quality estimates in."""
        return self.benchmark_folder / "remembered-quality-estimates.sqlite"

    @property
    def hand_offs(self) -> Path:
        """Where the Mac caches who-spoke-when's hand-offs to translation."""
        return self.benchmark_folder / "hand-offs"

    @contextlib.contextmanager
    def turn(self, whose: str) -> Iterator[None]:
        """Holds the Mac's one turn, shared by every checkout, for the block, first printing whose run it waits
        for. A turn ends however its run does, even if killed; which waiting run goes next is not promised."""
        lock = self.benchmark_folder / "turn.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        with lock.open("a+") as held:
            try:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                held.seek(0)
                print(f"Waiting for {held.read() or 'a run just starting'} to end.", flush=True)
                fcntl.flock(held, fcntl.LOCK_EX)
            held.truncate(0)
            held.write(f"the run of {whose}")
            held.flush()
            yield

    @property
    def runs(self) -> Path:
        """Where every run's folder is kept."""
        return self.benchmark_folder / "runs"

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
