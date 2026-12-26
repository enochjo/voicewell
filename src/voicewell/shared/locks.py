import fcntl
import os
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

__all__ = ["holding", "is_held", "tried", "waiting"]


@contextmanager
def holding(lock: Path) -> Iterator[None]:
    with lock.open("a") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        yield


@contextmanager
def tried(lock: Path) -> Iterator[bool]:
    with lock.open("a") as file:
        yield _got(file, fcntl.LOCK_EX)


def is_held(lock: Path) -> bool:
    with lock.open() as file:
        return not _got(file, fcntl.LOCK_SH)


def _got(file: IO[str], kind: int) -> bool:
    try:
        fcntl.flock(file, kind | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


@contextmanager
def waiting(now: Callable[[], float]) -> Iterator[Callable[[str], None]]:
    said, since = "", 0.0

    def waits_for(what: str) -> None:
        nonlocal said, since
        if what == said:
            return
        if not said:
            since = now()
        said = what
        print(f"Waiting for {what}.", file=sys.stderr, flush=True)

    try:
        yield waits_for
    finally:
        log = os.environ.get("VOICEWELL_WAITS")
        if said and log:
            waited = now() - since
            with Path(log).open("a") as waits:
                waits.write(f"{waited:.2f}\tthis run waited {waited:.0f} s for {said}\n")
