from __future__ import annotations

import fcntl
import json
import os
import re
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO, TypedDict

import pytest
from checkout import ROOT

BUDGET_MB: int = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["voicewell"]["memory"]["budget-mb"]

MAC_LEDGER = Path("/tmp/voicewell-memory-budget")
RUN_SETTING = "VOICEWELL_RUN"
WAITS_SETTING = "VOICEWELL_WAITS"
LOOK_AGAIN_SECONDS = 0.5

MEMORY_MB = re.compile(r"^MEMORY_MB = (\d+)$", re.MULTILINE)


def print_to_stderr(said: str) -> None:
    print(said, file=sys.stderr, flush=True)


class Held(TypedDict):
    run: int
    checkout: str
    command: str
    holds: int
    starts_run: bool


@dataclass
class Reservation:
    _entry: Path | None
    _run: int
    _say: Callable[[str], None]

    def grown(self, megabytes: int) -> None:
        if self._grown_if_fits(megabytes):
            return
        waited_from = time.monotonic()
        whom = self._other_holders()
        self._say(f"Waiting for the Mac's memory, held by {whom}.")
        while not self._grown_if_fits(megabytes):
            time.sleep(LOOK_AGAIN_SECONDS)
        waited = time.monotonic() - waited_from
        with open(os.environ[WAITS_SETTING], "a") as waits:
            waits.write(f"{waited:.2f}\tthis run waited {waited:.0f} s for {whom}\n")

    def _other_holders(self) -> str:
        assert self._entry is not None
        with _locked(self._entry.parent):
            live = _live(self._entry.parent)
        runs = {(held["run"], held["checkout"]) for held in live if held["holds"] > 0 and held["run"] != self._run}
        return " and ".join(f"run {run} in {checkout}" for run, checkout in sorted(runs)) or "a run that has ended"

    def _grown_if_fits(self, megabytes: int) -> bool:
        if self._entry is None or megabytes == 0:
            return True
        with _locked(self._entry.parent):
            live = _live(self._entry.parent)
            others = sum(held["holds"] for held in live if held["run"] != self._run)
            if others > 0 and sum(held["holds"] for held in live) + megabytes > BUDGET_MB:
                return False
            mine = json.loads(self._entry.read_text())
            mine["holds"] += megabytes
            self._entry.write_text(json.dumps(mine))
            return True


@contextmanager
def a_run(command: str, say: Callable[[str], None] = print_to_stderr) -> Iterator[Reservation]:
    if sys.platform != "darwin":
        yield Reservation(None, 0, say)
        return
    MAC_LEDGER.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack, _locked(MAC_LEDGER):
        live = _live(MAC_LEDGER)
        joined = os.environ.get(RUN_SETTING, "")
        starts_run = not any(str(held["run"]) == joined for held in live)
        named = os.getpid() if starts_run else int(joined)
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
        entry.write_text(json.dumps(record))
        held_entry = stack.pop_all()
    with held_entry:
        os.environ[RUN_SETTING] = str(named)
        try:
            yield Reservation(entry, named, say)
        finally:
            with _locked(MAC_LEDGER):
                entry.unlink()


@contextmanager
def _locked(ledger: Path) -> Iterator[None]:
    with (ledger / "ledger.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


@contextmanager
def _entry_held(ledger: Path) -> Iterator[IO[str]]:
    path = ledger / f"{os.getpid()}-{time.monotonic_ns()}.json"
    with path.open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield handle


def _live(ledger: Path) -> list[Held]:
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
    return " ".join([Path(sys.argv[0]).name, *sys.argv[1:]])


_run = ExitStack()


def pytest_cmdline_main(config: pytest.Config) -> int | None:
    if sys.platform != "darwin" or RUN_SETTING in os.environ:
        return None
    print_to_stderr("Tests run only by name, through scripts/test, which says what can be named.")
    return 4


def pytest_configure(config: pytest.Config) -> None:
    capturing = config.pluginmanager.getplugin("capturemanager")

    def say(said: str) -> None:
        if capturing is None:
            print_to_stderr(said)
            return
        with capturing.global_and_fixture_disabled():
            print_to_stderr(said)

    reservation = _run.enter_context(a_run(started_as(), say))
    running = {Path(str(argument).split("::")[0]).resolve() for argument in config.args}
    reservation.grown(sum(_seam_size(test) for test in running if test.is_file()))


def _seam_size(test: Path) -> int:
    size = MEMORY_MB.search(test.read_text())
    return int(size.group(1)) if size else 0


def pytest_unconfigure(config: pytest.Config) -> None:
    _run.close()


if __name__ == "__main__":
    megabytes, *command = sys.argv[1:]
    with a_run(" ".join(command)) as held:
        held.grown(int(megabytes))
        sys.exit(subprocess.run(command, check=False).returncode)
