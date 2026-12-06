"""Bench runs on one machine take turns (#117, ADR 142): two at once push the owner's 8 GB Mac into swap."""

import contextlib
import fcntl
import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TurnToPlay:
    """`whose` is the run's branch and `started` a time as a person reads it; `line` is shared by every checkout."""

    line: Path
    whose: str
    started: str


@contextlib.contextmanager
def taking(turn: TurnToPlay) -> Iterator[None]:
    """Holds the turn for the block, first come first served, after printing whose run it waits for, if any. A turn
    ends however its run does, even when its process is killed."""
    line = turn.line
    line.mkdir(parents=True, exist_ok=True)
    # Places in line are handed out one at a time; a lock the system holds frees itself however its process ends.
    with (line / "places").open("a") as handing_out_places:
        fcntl.flock(handing_out_places, fcntl.LOCK_EX)
        earlier = sorted(line.glob("*.ticket"))
        place = int(earlier[-1].stem) + 1 if earlier else 1
        ticket = line / f"{place:012d}.ticket"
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
