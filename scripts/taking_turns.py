"""Test runs on the Mac take turns (#424): a run of the tests waits until no other run on the Mac is going.

Several agents testing at once ran the owner's 8 GB Mac out of memory, so every run takes one lock, shared by every
checkout and worktree and kept outside them all. pytest loads this file as a plugin on every run (pyproject.toml's
pytest settings), however the run was started, and holds the lock from start-up until it ends. Vitest, however it was
started, runs this file as a command before its tests (vitest.config.ts's global setup, test-runs-take-turns.mjs):
`python3 scripts/taking_turns.py <how the run was started>...` takes the lock for that run, prints "held" once its
turn has come, and lets the lock go once the run closes its input, as it does on ending, however it ends. The suite
(scripts/check_runs.py) takes it before starting its clock, so the Slow line and the Hang stop time the tests, not the
wait; the test runners it starts see the lock is theirs already. The Checks run no tests and never take it.

The operating system holds the lock for the run and lets it go when the run ends, however it ends, a crash included,
so a lock whose holder is no longer running never blocks the next run. A run that has to wait says which run it waits
for, as the holder wrote itself into the lock's file.

Off the Mac (the checks on GitHub, a GPU) there is no lock. VOICEWELL_TEST_LOCK names another lock file to take turns
at, on any machine.

It doesn't import pytest, so the shape check doesn't take it for a test. It runs on any Python 3 the Mac has, as
Vitest may be started outside the project's own.
"""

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
    """Holds the lock while inside, first waiting, and saying so, while another run holds it. Holds nothing off the
    Mac, or when the run that started this one holds the lock already."""
    lock = the_lock()
    if lock is None or os.environ.get(HELD_SETTING) == str(lock):
        yield
        return
    with lock.open("a+") as held:
        wait_for_turn(held, say)
        held.truncate(0)
        held.write(f"run {os.getpid()} in {Path.cwd()}, started at {datetime.now().astimezone():%H:%M:%S}: {command()}")  # noqa: TID251 - Outside systems are ports, handed in: the tooling isn't Voicewell and no startup hands it the clock, so it times real runs by the machine's
        held.flush()
        os.environ[HELD_SETTING] = str(lock)
        try:
            yield
        finally:
            os.environ.pop(HELD_SETTING, None)
            held.truncate(0)
        # Closing the file lets the lock go.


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
        started = time.monotonic()  # noqa: TID251 - Outside systems are ports, handed in: the tooling isn't Voicewell and no startup hands it the clock, so it times real runs by the machine's
        say(f"Waiting for the test run already going on this Mac to end, so the two don't run at once: {holder}")
        fcntl.flock(held, fcntl.LOCK_EX)
        waited = time.monotonic() - started  # noqa: TID251 - Outside systems are ports, handed in: the tooling isn't Voicewell and no startup hands it the clock, so it times real runs by the machine's
        say(f"Its turn came after {waited:.0f} s of waiting; the tests start now.")


def command() -> str:
    """How this run was started, its program by name alone."""
    return " ".join([Path(sys.argv[0]).name, *sys.argv[1:]])


# pytest's side: the lock is taken as pytest starts, before any test is collected, and let go as it ends.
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
    # Vitest's side: the run is named by the arguments, as `command` names a run.
    sys.argv = sys.argv[1:]
    with taking_turns():
        print("held", flush=True)
        sys.stdin.read()
