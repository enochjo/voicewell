"""The Mac as the Benchmark sees it. Runs on one Mac play at once up to a cap, shared by every checkout: past it, the
owner's 8 GB Mac would swap. Runs past the cap wait for a turn."""

import contextlib
import fcntl
import itertools
import time
from collections.abc import Iterator, Sequence
from typing import IO
from dataclasses import dataclass
from pathlib import Path

from voicewell.clock import Clock
from voicewell.home_shelf import HomeShelf


# How long a run waiting for a turn waits before trying for one again; a run plays for minutes. Guessed.
_TRIED_AGAIN_AFTER_S = 0.5


@dataclass(frozen=True)
class Mac:
    """`benchmark_folder` is shared by every checkout on the Mac: runs are kept there, take turns there, at most
    `runs_at_once` at once, and the Mac keeps its copies of Test sets and Stored model outputs, with the training
    examples made from them, its remembered decoding, Haiku's remembered replies and Quality estimates, and
    who-spoke-when's cached hand-offs, there."""

    shelf: HomeShelf
    benchmark_folder: Path
    clock: Clock
    runs_at_once: int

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
        """Holds one of the Mac's `runs_at_once` turns, shared by every checkout, for the block, saying whose runs it waits
        for if all are held. A turn ends however its run does, even if killed; which waiting run goes next isn't promised."""
        self.benchmark_folder.mkdir(parents=True, exist_ok=True)
        with contextlib.ExitStack() as opened:
            # One file a turn: a lock on a file is let go when its process ends, however it ends.
            turns = [
                opened.enter_context((self.benchmark_folder / f"turn-{number}.lock").open("a+"))
                for number in range(1, self.runs_at_once + 1)
            ]
            waited = False
            while (held := _free(turns)) is None:
                if not waited:
                    print(f"Waiting for {_holders(turns)} to end.", flush=True)
                    waited = True
                # Locks can't be waited on together, so each is tried again in a while.
                time.sleep(_TRIED_AGAIN_AFTER_S)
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


def _free(turns: Sequence[IO[str]]) -> IO[str] | None:
    """The first of `turns` no run holds, now held; None when every one is held."""
    for turn in turns:
        # Another run holds this one, so the next is tried.
        with contextlib.suppress(BlockingIOError):
            fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return turn
    return None


def _holders(turns: Sequence[IO[str]]) -> str:
    """Whose runs hold `turns`, as each wrote it, joined by "or"."""
    holders = []
    for turn in turns:
        turn.seek(0)
        holders.append(turn.read() or "a run just starting")
    return " or ".join(holders)
