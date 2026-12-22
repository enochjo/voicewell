"""Test runs share the Mac's memory through one budget: a run reserves what it will use, waits only while the Mac's runs
would hold more, and gives it back as it ends, even by crashing. Each wait is said as it begins, naming whom for, and
again, with its length, last: by the entry command the run is part of, or else by the run. A second run from a checkout already running one is refused. Off the
Mac nothing reserves."""

# No pytest import, or the shape check would take this for a test.

from __future__ import annotations

import fcntl
import json
import os
import re
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from project_settings import MEMORY_MB_OF, ROOT, SEAM_TEST

# Outside every checkout, so every checkout and worktree reserves from the one budget.
MAC_LEDGER = Path("/tmp/voicewell-memory-budget")
# Set for the programs a run starts, naming the run, so what it starts reserves as part of it.
RUN_SETTING = "VOICEWELL_RUN"
# Names the file the entry command this run is part of adds each wait to, its seconds then whom it waited for, one a
# line, tab apart.
WAITS_SETTING = "VOICEWELL_WAITS"
# How often a waiting run looks again whether it fits; guessed, well under a run's length.
LOOK_AGAIN_SECONDS = 0.5

# A seam that loads models says what to reserve for it as its test file's MEMORY_MB, in MB; one without reserves none.
MEMORY_MB = re.compile(r"^MEMORY_MB = (\d+)$", re.MULTILINE)


def print_to_stderr(said: str) -> None:
    print(said, file=sys.stderr, flush=True)


@dataclass
class Reservation:
    """What one program of a run holds of the budget; it only grows, and is given back when the run ends."""

    # The program's entry in the ledger, or none off the Mac, where nothing reserves.
    _entry: Path | None
    _run: int
    _say: Callable[[str], None]

    def grown(self, megabytes: int) -> None:
        """Holds `megabytes` more, first waiting while that would put the Mac's runs over the budget."""
        if self.grown_if_fits(megabytes):
            return
        waited_from = time.monotonic()
        whom = self._other_holders()
        self._say(f"Waiting for the Mac's memory, held by {whom}.")
        while not self.grown_if_fits(megabytes):
            time.sleep(LOOK_AGAIN_SECONDS)
        waited = time.monotonic() - waited_from
        self._told(waited, f"this run waited {waited:.0f} s for {whom}")

    def _other_holders(self) -> str:
        assert self._entry is not None
        with _locked(self._entry.parent):
            live = _live(self._entry.parent)
        runs = {(held["run"], held["checkout"]) for held in live if held["holds"] > 0 and held["run"] != self._run}
        return " and ".join(f"run {run} in {checkout}" for run, checkout in sorted(runs)) or "a run that has ended"

    def grown_if_fits(self, megabytes: int) -> bool:
        """Holds `megabytes` more if the Mac's runs then hold no more than the budget, or no other run holds any."""
        if self._entry is None or megabytes == 0:
            return True
        with _locked(self._entry.parent):
            live = _live(self._entry.parent)
            others = sum(held["holds"] for held in live if held["run"] != self._run)
            if others > 0 and sum(held["holds"] for held in live) + megabytes > MEMORY_MB_OF["budget"]:
                return False
            mine = json.loads(self._entry.read_text())
            mine["holds"] += megabytes
            self._entry.write_text(json.dumps(mine))
            return True

    def _told(self, seconds: float, wait: str) -> None:
        """Gives a wait to the entry command the run is part of, or else keeps it with the run, to say at its end."""
        if waits := os.environ.get(WAITS_SETTING):
            with open(waits, "a") as record:
                record.write(f"{seconds:.2f}\t{wait}\n")
            return
        assert self._entry is not None
        with _locked(self._entry.parent):
            for held in _live(self._entry.parent):
                if held["run"] == self._run and held["starts_run"]:
                    entry = self._entry.parent / held["file"]
                    started = json.loads(entry.read_text())
                    started["waits"].append(wait)
                    entry.write_text(json.dumps(started))


@contextmanager
def a_run(command: str, say: Callable[[str], None] = print_to_stderr, run: int | None = None) -> Iterator[Reservation]:
    """This program's part of a run, holding nothing yet: of the run that started it, else a run of its own, named by
    `run` or this program. A run of its own is refused, exiting, while another from this checkout runs or waits."""
    if sys.platform != "darwin":
        yield Reservation(None, 0, say)
        return
    MAC_LEDGER.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack, _locked(MAC_LEDGER):
        live = _live(MAC_LEDGER)
        joined = os.environ.get(RUN_SETTING, "")
        starts_run = not any(str(held["run"]) == joined for held in live)
        named = (run or os.getpid()) if starts_run else int(joined)
        if starts_run:
            for held in live:
                if held["checkout"] == str(ROOT) and held["starts_run"]:
                    sys.exit(
                        f"This run is refused: run {held['run']} in {ROOT} is already running or waiting from "
                        f"this checkout ({held['command']}). Wait for it to end, or stop it."
                    )
        handle = stack.enter_context(_entry_held(MAC_LEDGER))
        entry = Path(handle.name)
        record = {"run": named, "checkout": str(ROOT), "command": command, "holds": 0, "starts_run": starts_run}
        entry.write_text(json.dumps({**record, "file": entry.name, "waits": []}))
        held_entry = stack.pop_all()
    with held_entry:
        before = os.environ.get(RUN_SETTING)
        os.environ[RUN_SETTING] = str(named)
        try:
            yield Reservation(entry, named, say)
        finally:
            if before is None:
                os.environ.pop(RUN_SETTING, None)
            else:
                os.environ[RUN_SETTING] = before
            with _locked(MAC_LEDGER):
                waits = json.loads(entry.read_text())["waits"]
                entry.unlink()
            for wait in waits:
                say(wait)


@contextmanager
def _locked(ledger: Path) -> Iterator[None]:
    """Holds the ledger alone while inside, so what is read in it stays true until written."""
    with (ledger / "ledger.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


@contextmanager
def _entry_held(ledger: Path) -> Iterator[IO[str]]:
    """A new entry in the ledger, kept locked while this program lives, so a program that dies leaves it unlocked."""
    path = ledger / f"{os.getpid()}-{time.monotonic_ns()}.json"
    with path.open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield handle


def _live(ledger: Path) -> list[dict[str, Any]]:
    """Every entry whose program still lives, forgetting the rest; read with the ledger held."""
    live = []
    for entry in ledger.glob("*.json"):
        with entry.open() as reading:
            try:
                fcntl.flock(reading, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                live.append(json.loads(entry.read_text()))
                continue
        entry.unlink()
    return live


def started_as() -> str:
    """How this program was started, its program by name alone."""
    return " ".join([Path(sys.argv[0]).name, *sys.argv[1:]])


# pytest reserves for the seams it runs as it starts, before any test is collected.
_run = ExitStack()


def started_by_no_name() -> bool:
    """Whether this run of the Tests is on the Mac and scripts/test didn't start it, saying why that is refused."""
    if sys.platform != "darwin" or RUN_SETTING in os.environ:
        return False
    print_to_stderr("Tests run only by name, through scripts/test, which says what can be named.")
    return True


def pytest_cmdline_main(config: Any) -> int | None:
    """Refuses a pytest that scripts/test didn't start."""
    return 4 if started_by_no_name() else None


def pytest_configure(config: Any) -> None:
    capturing = config.pluginmanager.getplugin("capturemanager")

    def say(said: str) -> None:
        # pytest captures what is printed; a run's waits are said where they are seen.
        if capturing is None:
            print_to_stderr(said)
            return
        with capturing.global_and_fixture_disabled():
            print_to_stderr(said)

    reservation = _run.enter_context(a_run(started_as(), say))
    running = {Path(str(argument).split("::")[0]).resolve() for argument in config.args}
    reservation.grown(sum(_seam_size(test) for where in running for test in _test_files(where)))


def _test_files(where: Path) -> list[Path]:
    """The Python test files a run of `where`, a test file or a folder, may collect."""
    if where.is_file():
        return [where]
    found = []
    for folder, inside, files in os.walk(where):
        inside[:] = [name for name in inside if not name.startswith(".") and name != "node_modules"]
        found += [Path(folder) / name for name in files if SEAM_TEST.search(name) and name.endswith(".py")]
    return found


def _seam_size(test: Path) -> int:
    size = MEMORY_MB.search(test.read_text())
    return int(size.group(1)) if size else 0


def pytest_unconfigure(config: Any) -> None:
    _run.close()


def _held_until_input_ends(reservation: Reservation) -> None:
    """Says "held" and the run's name, then reserves one more WebKit page for each line read, answering "yes" or "no"."""
    print(f"held {os.environ[RUN_SETTING]}" if RUN_SETTING in os.environ else "held", flush=True)
    for _line in sys.stdin:
        print("yes" if reservation.grown_if_fits(MEMORY_MB_OF["webkit-page"]) else "no", flush=True)


if __name__ == "__main__":
    # A part held by a program of its own until its input ends: a Vitest run of the Tests, another run, or a WebKit browser.
    match sys.argv[1:]:
        case ["tests", *_] if started_by_no_name():
            sys.exit(4)
        case ["tests" | "run", pid, *vitest_started_as]:
            with a_run(" ".join(vitest_started_as), run=int(pid)) as reservation:
                _held_until_input_ends(reservation)
        case ["webkit"]:
            with a_run("a WebKit browser") as reservation:
                reservation.grown(MEMORY_MB_OF["webkit-browser"] + MEMORY_MB_OF["webkit-page"])
                _held_until_input_ends(reservation)
        case _:
            sys.exit("Usage: memory_budget.py tests <pid> <command>... | run <pid> <command>... | webkit")
