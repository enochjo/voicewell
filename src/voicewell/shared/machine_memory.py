import json
import os
import time
from collections.abc import Callable, Generator, Iterable, Sequence
from contextlib import AbstractContextManager, ExitStack, contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from voicewell.shared.clock import MachineClock
from voicewell.shared.locks import holding, is_held, waiting
from voicewell.shared.wire import read_answer

__all__ = ["AlreadyRunning", "a_run", "the_one_run_here"]

_RUN_SETTING = "VOICEWELL_RUN"

_BUDGET_MB = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // 2 // 1_000_000

_MACHINE_LEDGER = Path("/tmp/voicewell-memory-budget")
_LEDGER_LOCK = _MACHINE_LEDGER / "ledger.lock"
_MEMORY_FREES_SECONDS = 0.5

_CHECKOUT = str(Path(__file__).resolve().parents[3])


class AlreadyRunning(Exception):
    def __init__(self, held: "_Held") -> None:
        super().__init__(
            f"run {held.run} in {held.checkout} is already running or waiting from this checkout ({held.command})"
        )


@dataclass(frozen=True)
class _Held:
    run: int
    checkout: str
    command: str
    holds: int
    starts_run: bool
    wants: int
    asked_at: float


def a_run(command: str, clock: MachineClock, *, megabytes: int) -> AbstractContextManager[None]:
    return _entered(command, clock, megabytes=megabytes, starts_run=lambda _live: False)


def the_one_run_here(command: str, clock: MachineClock, *, megabytes: int) -> AbstractContextManager[None]:
    return _entered(command, clock, megabytes=megabytes, starts_run=_takes_the_checkout)


@contextmanager
def _entered(
    command: str, clock: MachineClock, *, megabytes: int, starts_run: Callable[[Sequence[_Held]], bool]
) -> Generator[None, None, None]:
    _MACHINE_LEDGER.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack, holding(_LEDGER_LOCK):
        live = _live()
        joined = os.environ.get(_RUN_SETTING)
        joins = any(str(held.run) == joined for held in live)
        starts = not joins and starts_run(live)
        run = int(joined) if joined is not None and joins else os.getpid()
        asked_at = clock.machine_seconds()
        entry = _MACHINE_LEDGER / f"{os.getpid()}-{round(asked_at * 1_000_000_000)}.json"
        stack.enter_context(holding(entry))
        record = _Held(
            run=run,
            checkout=_CHECKOUT,
            command=command,
            holds=0,
            starts_run=starts,
            wants=megabytes,
            asked_at=asked_at,
        )
        _keep(entry, record)
        held_entry = stack.pop_all()
    with held_entry:
        os.environ[_RUN_SETTING] = str(run)
        try:
            _wait_to_hold(entry, clock)
            yield
        finally:
            with holding(_LEDGER_LOCK):
                entry.unlink()


def _takes_the_checkout(live: Sequence[_Held]) -> bool:
    for held in live:
        if held.checkout == _CHECKOUT and held.starts_run:
            raise AlreadyRunning(held)
    return True


def _wait_to_hold(entry: Path, clock: MachineClock) -> None:
    with waiting(clock.machine_seconds) as waits_for:
        while (kept_by := _hold_unless_kept(entry)) is not None:
            waits_for(f"the machine's memory, {kept_by}")
            time.sleep(_MEMORY_FREES_SECONDS)


def _hold_unless_kept(entry: Path) -> str | None:
    with holding(_LEDGER_LOCK):
        mine = _read(entry)
        wants = mine.wants
        live = _live()
        others = [held for held in live if held.run != mine.run]
        holders = [held for held in others if held.holds > 0]
        first = [held for held in others if held.wants > 0 and held.asked_at < mine.asked_at]
        run_holds_some = any(held.holds > 0 for held in live if held.run == mine.run)
        if wants > 0 and holders and sum(held.holds for held in live) + wants > _BUDGET_MB:
            return f"held by {_named(holders)}"
        if wants > 0 and first and not run_holds_some:
            return f"asked for first by {_named(first)}"
        _keep(entry, replace(mine, holds=wants, wants=0))
        return None


def _named(entries: Iterable[_Held]) -> str:
    runs = sorted({(held.run, held.checkout) for held in entries})
    return " and ".join(f"run {run} in {checkout}" for run, checkout in runs)


def _live() -> list[_Held]:
    live = []
    for entry in _MACHINE_LEDGER.glob("*.json"):
        if is_held(entry):
            live.append(_read(entry))
        else:
            entry.unlink()
    return live


@dataclass(frozen=True)
class _Kept:
    run: int
    checkout: str
    command: str
    holds: int
    starts_run: bool
    wants: int | None
    asked_at: float | None


def _read(entry: Path) -> _Held:
    kept = read_answer(entry.read_text(encoding="utf-8"), _Kept)
    return _Held(
        kept.run,
        kept.checkout,
        command=kept.command,
        holds=kept.holds,
        starts_run=kept.starts_run,
        wants=0 if kept.wants is None else kept.wants,
        asked_at=0.0 if kept.asked_at is None else kept.asked_at,
    )


def _keep(entry: Path, held: _Held) -> None:
    entry.write_text(json.dumps(asdict(held)), encoding="utf-8")
