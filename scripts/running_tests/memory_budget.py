import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

import pytest
from checkout import ROOT

from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.locks import holding, is_held, waiting

_BUDGET_MB = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // 2 // 1_000_000

_MACHINE_LEDGER = Path("/tmp/voicewell-memory-budget")
_LEDGER_LOCK = _MACHINE_LEDGER / "ledger.lock"
_ONLY_BY_NAME = json.loads(Path(__file__).with_name("only_by_name.json").read_text())
_RUN_SETTING: str = _ONLY_BY_NAME["setting"]
_LOOK_AGAIN_SECONDS = 0.5

_MEMORY_MB = re.compile(r"^MEMORY_MB = (\d+)$", re.MULTILINE)

_seconds = SystemClock().machine_seconds


class _Held(TypedDict):
    run: int
    checkout: str
    command: str
    holds: int
    starts_run: bool


@dataclass
class Reservation:
    _entry: Path
    _run: int

    def grown(self, megabytes: int) -> None:
        with waiting(_seconds) as waits_for:
            while not self._grown_if_fits(megabytes):
                waits_for(f"the machine's memory, held by {self._other_holders()}")
                time.sleep(_LOOK_AGAIN_SECONDS)

    def _other_holders(self) -> str:
        with holding(_LEDGER_LOCK):
            live = _live(self._entry.parent)
        runs = {(held["run"], held["checkout"]) for held in live if held["holds"] > 0 and held["run"] != self._run}
        return " and ".join(f"run {run} in {checkout}" for run, checkout in sorted(runs)) or "a run that has ended"

    def _grown_if_fits(self, megabytes: int) -> bool:
        if megabytes == 0:
            return True
        with holding(_LEDGER_LOCK):
            live = _live(self._entry.parent)
            others = sum(held["holds"] for held in live if held["run"] != self._run)
            if others > 0 and sum(held["holds"] for held in live) + megabytes > _BUDGET_MB:
                return False
            mine = json.loads(self._entry.read_text())
            mine["holds"] += megabytes
            self._entry.write_text(json.dumps(mine))
            return True


@contextmanager
def a_run(command: str) -> Iterator[Reservation]:
    _MACHINE_LEDGER.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack, holding(_LEDGER_LOCK):
        live = _live(_MACHINE_LEDGER)
        joined = os.environ.get(_RUN_SETTING, "")
        starts_run = not any(str(held["run"]) == joined for held in live)
        named = os.getpid() if starts_run else int(joined)
        if starts_run:
            for held in live:
                if held["checkout"] == str(ROOT) and held["starts_run"]:
                    print(
                        f"This run is refused: run {held['run']} in {ROOT} is already running or waiting from "
                        f"this checkout ({held['command']}). Wait for it to end, or stop it.",
                        file=sys.stderr,
                    )
                    sys.exit(2)
        entry = _MACHINE_LEDGER / f"{os.getpid()}-{round(_seconds() * 1_000_000_000)}.json"
        stack.enter_context(holding(entry))
        record = {"run": named, "checkout": str(ROOT), "command": command, "holds": 0, "starts_run": starts_run}
        entry.write_text(json.dumps(record))
        held_entry = stack.pop_all()
    with held_entry:
        os.environ[_RUN_SETTING] = str(named)
        try:
            yield Reservation(entry, named)
        finally:
            with holding(_LEDGER_LOCK):
                entry.unlink()


def other_checkouts_busy() -> list[str]:
    _MACHINE_LEDGER.mkdir(parents=True, exist_ok=True)
    with holding(_LEDGER_LOCK):
        return sorted({held["checkout"] for held in _live(_MACHINE_LEDGER)} - {str(ROOT)})


def _live(ledger: Path) -> list[_Held]:
    live = []
    for entry in ledger.glob("*.json"):
        if is_held(entry):
            live.append(json.loads(entry.read_text()))
        else:
            entry.unlink()
    return live


def started_as() -> str:
    return " ".join([Path(sys.argv[0]).name, *sys.argv[1:]])


_run = ExitStack()


def pytest_cmdline_main(config: pytest.Config) -> int | None:
    if _RUN_SETTING in os.environ:
        return None
    print(_ONLY_BY_NAME["refusal"], file=sys.stderr)
    status: int = _ONLY_BY_NAME["status"]
    return status


def pytest_configure(config: pytest.Config) -> None:
    reservation = _run.enter_context(a_run(started_as()))
    running = {Path(str(argument).split("::")[0]).resolve() for argument in config.args}
    capturing = config.pluginmanager.getplugin("capturemanager")
    assert capturing is not None
    with capturing.global_and_fixture_disabled():
        reservation.grown(sum(_seam_size(test) for test in running if test.is_file()))


def _seam_size(test: Path) -> int:
    sizes = (_MEMORY_MB.search(file.read_text()) for file in (test, test.parent / "__init__.py") if file.is_file())
    return next((int(size[1]) for size in sizes if size), 0)


def pytest_unconfigure(config: pytest.Config) -> None:
    _run.close()


if __name__ == "__main__":
    sized_as, *command = sys.argv[1:]
    with a_run(" ".join(command)) as held:
        held.grown(_seam_size(ROOT / sized_as))
        sys.exit(subprocess.run(command, check=False).returncode)
