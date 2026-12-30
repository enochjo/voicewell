import fcntl
import os
import sys
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

__all__ = ["holding", "is_held", "taken_while_open", "tried", "waiting"]


@contextmanager
def holding(lock: Path) -> Generator[None, None, None]:
    with lock.open("a", encoding="utf-8") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        yield


@contextmanager
def tried(lock: Path) -> Generator[bool, None, None]:
    with lock.open("a", encoding="utf-8") as file:
        yield _got(file, fcntl.LOCK_EX)


def taken_while_open(open_file: int) -> bool:
    return _got(open_file, fcntl.LOCK_EX)


def is_held(lock: Path) -> bool:
    with lock.open(encoding="utf-8") as file:
        return not _got(file, fcntl.LOCK_SH)


def _got(file: IO[str] | int, kind: int) -> bool:
    try:
        fcntl.flock(file, kind | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


@contextmanager
def waiting(now: Callable[[], float]) -> Generator[Callable[[str], None], None, None]:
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
            with Path(log).open("a", encoding="utf-8") as waits:
                waits.write(f"{waited:.2f}\tthis run waited {waited:.0f} s for {said}\n")
