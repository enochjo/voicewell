import fcntl
import os
import sys
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from voicewell.shared.tasks import WentWrong

__all__ = ["HeldByAnother", "Mine", "holding", "is_held", "tried", "waiting"]


@dataclass(frozen=True)
class Mine:
    pass


@dataclass(frozen=True)
class HeldByAnother(WentWrong):
    pass


@contextmanager
def holding(lock: Path) -> Generator[None, None, None]:
    with lock.open("a", encoding="utf-8") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        yield


@contextmanager
def tried(lock: Path) -> Generator[Mine | HeldByAnother, None, None]:
    with lock.open("a", encoding="utf-8") as file:
        yield _got(file, fcntl.LOCK_EX)


def is_held(lock: Path) -> bool:
    with lock.open(encoding="utf-8") as file:
        return isinstance(_got(file, fcntl.LOCK_SH), HeldByAnother)


def _got(file: IO[str], kind: int) -> Mine | HeldByAnother:
    try:
        fcntl.flock(file, kind | fcntl.LOCK_NB)
    except BlockingIOError:
        return HeldByAnother()
    return Mine()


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
        if said and log is not None:
            waited = now() - since
            with Path(log).open("a", encoding="utf-8") as waits:
                waits.write(f"{waited:.2f}\tthis run waited {waited:.0f} s for {said}\n")
