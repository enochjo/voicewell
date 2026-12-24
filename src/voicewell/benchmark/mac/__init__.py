"""The Mac as the Benchmark sees it: its Benchmark folder, shared by every checkout, and one run's turn at a time, as the
owner's 8 GB Mac swaps with more; what it remembers between runs, and the players a run plays its Clips on."""

import contextlib
import fcntl
import itertools
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import HomeShelf


class Stopped(Exception):
    """Why a command of the Benchmark can't go on, in one short line of plain English, with nothing kept."""


@dataclass(frozen=True)
class Mac:
    """The Mac, reading the Home shelf `shelf` and the time by `clock`, all it keeps in `benchmark_folder`: its runs, its
    copies of what the Home shelf keeps, and what one run leaves for the next to reuse."""

    shelf: HomeShelf
    benchmark_folder: Path
    clock: Clock

    @property
    def test_sets(self) -> Path:
        """Where the Mac keeps its copies of Test sets."""
        return self.benchmark_folder / "test-sets"

    @property
    def stored_outputs(self) -> Path:
        """Where the Mac keeps its copies of Stored model outputs."""
        return self.benchmark_folder / "stored-model-outputs"

    @property
    def remembered_decoding(self) -> Path:
        """The file the Mac remembers word decoding in."""
        return self.benchmark_folder / "remembered-decoding.sqlite"

    @property
    def remembered_replies(self) -> Path:
        """The file the Mac remembers Haiku's replies in: its Translation requests."""
        return self.benchmark_folder / "remembered-replies.sqlite"

    @property
    def remembered_estimates(self) -> Path:
        """The file the Mac remembers Quality estimates in."""
        return self.benchmark_folder / "remembered-quality-estimates.sqlite"

    @property
    def transcripts(self) -> Path:
        """Where the Mac keeps what a session's Transcript told of each Clip played."""
        return self.benchmark_folder / "transcripts"

    @property
    def runs(self) -> Path:
        """Where every run's folder is kept."""
        return self.benchmark_folder / "runs"

    @contextlib.contextmanager
    def turn(self, whose: str) -> Iterator[None]:
        """Holds the Mac's one turn, shared by every checkout, for the block, saying whose run it waits for if it is held.
        A turn ends however its run does, even if killed; which waiting run goes next isn't promised."""
        # One at a time is the fastest of nine Diarization runs that doesn't swap (2026-12-17): 1 at a time ~380 s dry;
        # 2 at once 266 s, 3 at once 202-226 s and 8 at once 355 s all swapped 0.5-4 GB (#1001).
        self.benchmark_folder.mkdir(parents=True, exist_ok=True)
        # A lock on a file is let go when its process ends, however it ends.
        with (self.benchmark_folder / "turn-1.lock").open("a+") as turn:
            try:
                fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                turn.seek(0)
                print(f"Waiting for {turn.read() or 'a run just starting'} to end.", flush=True)
                fcntl.flock(turn, fcntl.LOCK_EX)
            turn.truncate(0)
            turn.write(f"the run of {whose}")
            turn.flush()
            yield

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
