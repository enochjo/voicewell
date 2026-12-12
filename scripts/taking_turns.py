"""A test run on the Mac waits until no other test run on the Mac is going, saying which run it waits for, so agents
testing at once can't run the 8 GB Mac out of memory. A run that ends, even by crashing, lets its turn go. Off the Mac
nothing waits, unless VOICEWELL_TEST_LOCK names a lock file. As a command, it prints "held" once its turn has come and
keeps it until its input closes."""

# No pytest import, or the shape check would take this for a test. Any Python 3 runs it, as Vitest may start outside
# the project's own.

from __future__ import annotations

import fcntl
import os
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from datetime import datetime
from pathlib import Path
from typing import IO, Any

# Outside every checkout, so every checkout and worktree takes turns at the one lock.
MAC_LOCK = Path("/tmp/voicewell-test-runs.lock")
# Names another lock to take turns at, in place of the Mac's.
LOCK_SETTING = "VOICEWELL_TEST_LOCK"
# Set for the programs a run starts, naming the lock it holds, so a run inside a run doesn't wait for its own parent.
HELD_SETTING = "VOICEWELL_TEST_LOCK_HELD"


def print_to_stderr(said: str) -> None:
    print(said, file=sys.stderr, flush=True)


@contextmanager
def taking_turns(say: Callable[[str], None] = print_to_stderr) -> Iterator[None]:
    """Holds this run's turn while inside, first waiting, and saying so, while another run has it. Holds nothing off the
    Mac, or when the run that started this one has the turn already."""
    lock = the_lock()
    if lock is None or os.environ.get(HELD_SETTING) == str(lock):
        yield
        return
    with lock.open("a+") as held:
        wait_for_turn(held, say)
        held.truncate(0)
        held.write(f"run {os.getpid()} in {Path.cwd()}, started at {datetime.now().astimezone():%H:%M:%S}: {command()}")  # noqa: TID251 - the tooling isn't Voicewell, so it times real runs by the machine's clock
        held.flush()
        os.environ[HELD_SETTING] = str(lock)
        try:
            yield
        finally:
            os.environ.pop(HELD_SETTING, None)
            held.truncate(0)


def the_lock() -> Path | None:
    """The lock this run takes turns at: the one VOICEWELL_TEST_LOCK names, else the Mac's; none off the Mac."""
    if named := os.environ.get(LOCK_SETTING):
        return Path(named)
    return MAC_LOCK if sys.platform == "darwin" else None


def wait_for_turn(held: IO[str], say: Callable[[str], None]) -> None:
    """Takes the lock, waiting while another run holds it, and saying which run that is."""
    try:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        held.seek(0)
        holder = held.read().strip() or "another test run"
        started = time.monotonic()  # noqa: TID251 - the tooling isn't Voicewell, so it times real runs by the machine's clock
        say(f"Waiting for the test run already going on this Mac to end, so the two don't run at once: {holder}")
        fcntl.flock(held, fcntl.LOCK_EX)
        waited = time.monotonic() - started  # noqa: TID251 - the tooling isn't Voicewell, so it times real runs by the machine's clock
        say(f"Its turn came after {waited:.0f} s of waiting; the tests start now.")


def command() -> str:
    """How this run was started, its program by name alone."""
    return " ".join([Path(sys.argv[0]).name, *sys.argv[1:]])


# pytest takes its turn as it starts, before any test is collected, so collecting is never run alongside another run.
_turn = ExitStack()


def pytest_configure(config: Any) -> None:
    capturing = config.pluginmanager.getplugin("capturemanager")

    def say(said: str) -> None:
        # pytest has already started capturing what is printed; a waiting run says so where it is seen.
        if capturing is None:
            print_to_stderr(said)
            return
        with capturing.global_and_fixture_disabled():
            print_to_stderr(said)

    _turn.enter_context(taking_turns(say))


def pytest_unconfigure(config: Any) -> None:
    _turn.close()


if __name__ == "__main__":
    # Vitest's run is named by its arguments.
    sys.argv = sys.argv[1:]
    with taking_turns():
        print("held", flush=True)
        sys.stdin.read()
