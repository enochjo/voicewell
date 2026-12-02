"""Bench runs taking turns on one machine (#117, ADR 142): two runs playing at once push the owner's 8 GB Mac into swap,
so both finish later than if they had taken turns."""

import contextlib
import enum
import fcntl
import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


class Lane(enum.Enum):
    """A line of runs taking turns, one run playing in each at a time: full Bench runs, or Quick looks, which never
    wait behind a full run."""

    FULL_RUNS = "full-runs"
    QUICK_LOOKS = "quick-looks"


@dataclass(frozen=True)
class TurnToPlay:
    """A run's turn to play in `lane`, among the runs of every checkout whose lanes are kept in the folder `lanes`, on
    one machine: the run `whose`, as the branch it is on, started at `started`, as a person reads a time."""

    lanes: Path
    lane: Lane
    whose: str
    started: str


@contextlib.contextmanager
def taking(turn: TurnToPlay) -> Iterator[None]:
    """Waits until every run that came earlier in `turn`'s lane has ended, first come first served, then holds the turn
    until the block ends. Whenever an earlier run is still playing, first prints at once, flushed, whose run it is and
    when it started, so a background command's output shows why this run hasn't started yet. A turn ends however its
    run does, even when its process is killed."""
    lane = turn.lanes / turn.lane.value
    lane.mkdir(parents=True, exist_ok=True)
    # Places in line are handed out one at a time; a lock the system holds frees itself however its process ends.
    with (lane / "line").open("a") as handing_out_places:
        fcntl.flock(handing_out_places, fcntl.LOCK_EX)
        earlier = sorted(lane.glob("*.ticket"))
        place = int(earlier[-1].stem) + 1 if earlier else 1
        ticket = lane / f"{place:012d}.ticket"
        held = ticket.open("w")
        fcntl.flock(held, fcntl.LOCK_EX)
        held.write(json.dumps({"whose": turn.whose, "started": turn.started}))
        held.flush()
    try:
        for earlier_ticket in earlier:
            _wait_for(earlier_ticket)
        yield
    finally:
        ticket.unlink()
        held.close()


def _wait_for(ticket: Path) -> None:
    """Waits until the run holding `ticket` ends, saying so first when it hasn't."""
    try:
        theirs = ticket.open()
    except FileNotFoundError:
        return
    with theirs:
        try:
            fcntl.flock(theirs, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            note = json.loads(theirs.read())
            print(
                f"Waiting for {note['whose']}'s run, started {note['started']}, to end; this run then plays by itself.",
                flush=True,
            )
            fcntl.flock(theirs, fcntl.LOCK_SH)
    # A killed run leaves its ticket behind.
    ticket.unlink(missing_ok=True)
