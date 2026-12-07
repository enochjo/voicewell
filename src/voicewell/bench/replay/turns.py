"""Bench runs on one machine take turns (#117, ADR 142): two at once push the owner's 8 GB Mac into swap."""

import contextlib
import fcntl
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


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
