"""One GPU for a remake (spec #433): rented from RunPod on the cheapest Card at the Bench's Price limit or less, one at
a time, for an hour at most, its Runpod log always kept before it is ended, however the work ends. It stays inside the
Bench; Renting keeps the RunPod port and the Card picker, which sessions share (ADR 102).

Two things end the GPU at the hour, so no rental costs much more than its Card's price for an hour. The Mac ends it
outright an hour after asking for it. And the GPU stops itself an hour after its command starts, from its own side, so
it stops even when the Mac sleeps, crashes or loses its connection: a detached timer on it runs `runpodctl pod stop`,
the way RunPod documents (docs.runpod.io/pods/manage-pods, "Stop a Pod"), with the key RunPod gives each GPU for itself
alone, `RUNPOD_API_KEY` there; the owner's own key is never sent. A stopped GPU bills only for its disk until it is
ended outright."""

import asyncio
import contextlib
import fcntl
import logging
import signal
import threading
from collections.abc import Callable, Coroutine, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any

from voicewell.bench.run_record import Stopped
from voicewell.clock import Clock
from voicewell.renting import BenchJob, Card, Ran, RunPod, rent_on_the_cheapest_cards

log = logging.getLogger(__name__)

# The Bench's Price limit, the most a GPU it rents may cost an hour, apart from the Front desk's: the owner sets it,
# and raises it only by merging a pull request that changes it here (spec #433).
PRICE_LIMIT = Decimal("1.00")
# The longest a GPU is rented for (spec #433).
HOUR = timedelta(hours=1)
# How long past its hour a GPU's Mac may still be ending it, keeping its Runpod log first, before another remake takes
# it for one left over: an unmeasured starting value (ADR 101).
_ENDING = timedelta(minutes=5)
# The start of the name a remake's GPU is rented under, followed by when its hour ends, in seconds since 1970, UTC.
_UNTIL = "until"
# Started first on the GPU, detached, so it outlives the command: stops the GPU an hour on with its own key, as RunPod
# documents scheduling a stop (docs.runpod.io/pods/manage-pods, "Stop a Pod").
SELF_STOP = (
    f"setsid nohup bash -c 'sleep {int(HOUR.total_seconds())}; runpodctl pod stop \"$RUNPOD_POD_ID\"' "
    "> /dev/null 2>&1 < /dev/null &"
)


@dataclass(frozen=True)
class GpuRenting:
    """How a remake rents its GPU: from `runpod`, its command sent `gpu_secrets`, the keys it needs (ADR 130)."""

    runpod: RunPod
    gpu_secrets: Mapping[str, str]


@dataclass(frozen=True)
class Receipt:
    """What one rented GPU was and cost: its `card`; how long it was rented, `took`, from asking for it to ending it, as
    the Mac measured it, which RunPod bills from (#78, #81); the folder `logs` its logs are kept in; and whether its
    Runpod log was kept there. It says each of these itself, in plain English."""

    card: Card
    took: timedelta
    logs: Path
    runpod_log_kept: bool

    def said(self) -> str:
        """What was rented, for how long, and what it cost by price and time, as "Rented one NVIDIA RTX A4000, at
        $0.60 an hour, for 1 min 0 s: about $0.01 by price × time."."""
        minutes, seconds = divmod(int(self.took.total_seconds()), 60)
        cost = self.card.dollars_per_hour * Decimal(self.took.total_seconds()) / 3600
        return (
            f"Rented one {self.card.name}, at ${self.card.dollars_per_hour:.2f} an hour, for {minutes} min {seconds} s: "
            f"about ${cost:.2f} by price × time."
        )

    def warnings(self) -> list[str]:
        """What the owner is warned of, a sentence each: that its Runpod log couldn't be kept, when it couldn't."""
        if self.runpod_log_kept:
            return []
        return [
            "The GPU's Runpod log couldn't be kept: RunPod didn't give it before the GPU was ended, or it couldn't be "
            "saved on this machine."
        ]

    def where_logs_are(self) -> str:
        """Where its logs are kept, a sentence."""
        return f"Its logs are kept in {self.logs}."


@dataclass(frozen=True)
class Worked:
    """A GPU's work that ran: how its command ended, `ran`, None when the hour ran out first; and the `receipt`."""

    ran: Ran | None
    receipt: Receipt


class OneGpu:
    """Runs a remake's work on one GPU rented as `renting` says, timed on `clock`, one remake at a time on this machine,
    each holding the file `lock` while it rents and runs."""

    def __init__(self, renting: GpuRenting, clock: Clock, lock: Path) -> None:
        self._runpod = renting.runpod
        self._secrets = renting.gpu_secrets
        self._clock = clock
        self._lock = lock

    def run(self, files: Callable[[Card], Mapping[str, bytes]], command: str, logs: Path) -> Worked | Stopped:
        """Rents one GPU on the cheapest Card free at PRICE_LIMIT an hour or less, as a Bench job, never a session;
        runs `command` there, after starting the GPU's own one-hour stop, from a folder holding the `files` given for
        its Card, with the secrets of its renting; and ends it once the command ends or an hour after asking for it,
        whichever is first. It keeps in the folder `logs`, made if need be, what the command printed, as `gpu.log`,
        and the GPU's Runpod log, read just before it is ended, as `gpu.runpod.log` (spec #191); a Runpod log that can't
        be read or kept never stops the GPU being ended, and the receipt says so.

        First ends every Bench GPU still running past its hour, as one left by a remake whose Mac died, keeping its Runpod log as `left-over-<RunPod's name for it>.runpod.log`. Stopped, renting
        nothing, when another remake on this machine is renting or running its GPU, or another remake's GPU is still
        within its hour, as only one is rented at a time; or when no Card at the Price limit or less has a GPU free.

        Stopped, saying what it rented and cost and where its logs are, when its command can't be run, as when RunPod
        can't be reached, the GPU's Runpod log kept and the GPU ended. Stopped at Ctrl-C, or, run on the main thread,
        by the terminate or hang-up signal, while it rents or runs, it still keeps the GPU's Runpod log and ends it,
        warning in the log what it rented and cost, then raises KeyboardInterrupt (spec #125, story 50)."""
        return asyncio.run(_stopped_as_at_ctrl_c(self._run(files, command, logs)))

    async def _run(self, files: Callable[[Card], Mapping[str, bytes]], command: str, logs: Path) -> Worked | Stopped:
        with _held(self._lock) as alone:
            # RunPod lists a GPU only once it is rented, so a remake on this machine that is renting is known by the lock.
            if not alone or await self._another_is_running(logs):
                return Stopped(
                    "Another remake's GPU is still running, and only one is rented at a time, so nothing was rented. "
                    "Run this again once it has ended, within the hour."
                )
            return await self._rented_and_run(files, command, logs)

    async def _rented_and_run(
        self, files: Callable[[Card], Mapping[str, bytes]], command: str, logs: Path
    ) -> Worked | Stopped:
        asked_at = self._clock.now()
        until = asked_at + HOUR
        job = BenchJob(f"{_UNTIL}{int(until.timestamp())}")
        cheapest = rent_on_the_cheapest_cards(
            partial(self._runpod.rent, rented_for=job), await self._runpod.cards(), PRICE_LIMIT
        )
        try:
            gpu, card = await anext(cheapest, (None, None))
        except BaseException:
            # A rental cut short may have started a GPU whose name never came back: it is found by its job, which no
            # other remake has, and ended, so none is left running (spec #433, story 31).
            for left, rented_for in (await self._runpod.rented()).items():
                if rented_for == job:
                    await self._end(left, logs / "gpu.runpod.log")
                    log.warning("The GPU rented as the remake stopped was ended; its logs are kept in %s.", logs)
            raise
        if gpu is None or card is None:
            return Stopped(
                f"No GPU at ${PRICE_LIMIT} an hour or less is free on RunPod right now, so nothing was rented. Try "
                "again later."
            )
        try:
            ran = await self._runpod.run(
                gpu,
                files(card),
                f"{SELF_STOP}\n{command}",
                self._secrets,
                (until - self._clock.now()).total_seconds(),
            )
        except Exception as failure:
            # However RunPod fails, the GPU is ended and what it cost is said (spec #433, stories 31 and 33).
            log.exception("The GPU's work couldn't be run")
            receipt = await self._ended(gpu, card, asked_at, None, logs)
            return Stopped(f"The GPU's work couldn't be run ({failure}). {receipt.said()} {receipt.where_logs_are()}")
        except BaseException:
            receipt = await self._ended(gpu, card, asked_at, None, logs)
            log.warning("The remake was stopped. %s %s", receipt.said(), receipt.where_logs_are())
            raise
        return Worked(ran, await self._ended(gpu, card, asked_at, ran, logs))

    async def _ended(self, gpu: str, card: Card, asked_at: datetime, ran: Ran | None, logs: Path) -> Receipt:
        """The receipt of `gpu`, on `card`, asked for at `asked_at`, once it is ended, what its command printed kept
        first in `logs` as `gpu.log` when it `ran` to an end, and its Runpod log as `gpu.runpod.log`."""
        if ran is not None:
            _kept(logs / "gpu.log", ran.output)
        runpod_log_kept = await self._end(gpu, logs / "gpu.runpod.log")
        return Receipt(card, self._clock.now() - asked_at, logs, runpod_log_kept)

    async def _another_is_running(self, logs: Path) -> bool:
        """Whether another remake's GPU is still within its hour; every Bench GPU past it is ended first, its Runpod
        log kept in `logs`."""
        now = self._clock.now()
        another = False
        for gpu, rented_for in (await self._runpod.rented()).items():
            if not isinstance(rented_for, BenchJob):
                continue
            if now < _until(rented_for) + _ENDING:
                another = True
            else:
                await self._end(gpu, logs / f"left-over-{gpu}.runpod.log")
        return another

    async def _end(self, gpu: str, runpod_log: Path) -> bool:
        """Ends the GPU `gpu`, keeping its Runpod log first as `runpod_log`; whether it was kept. A stop that comes
        while the log is read waits for the read, which takes a few seconds at most."""
        try:
            keeping = asyncio.create_task(self._keep_runpod_log(gpu, runpod_log))
            try:
                return await asyncio.shield(keeping)
            except asyncio.CancelledError:
                # Its Runpod log is lost once it is ended, so a stopped remake still keeps it (spec #191, story 5).
                await keeping
                raise
        finally:
            # Keeping its Runpod log never stops it being ended.
            await self._runpod.end(gpu)

    async def _keep_runpod_log(self, gpu: str, runpod_log: Path) -> bool:
        read = await self._runpod.runpod_log(gpu)
        return read is not None and _kept(runpod_log, read)


def _until(job: BenchJob) -> datetime:
    """When the hour of the remake's GPU rented as `job` ends. A Bench GPU named otherwise, as an earlier version named
    them, which the RunPod port still lists, has its hour read as ended long ago, so it is ended as one left over."""
    seconds = job.name.removeprefix(_UNTIL)
    return datetime.fromtimestamp(int(seconds) if seconds.isdigit() else 0, UTC)


@contextlib.contextmanager
def _held(lock: Path) -> Iterator[bool]:
    """Holds the file `lock`, made if need be, until the block ends, when no other holds it; whether it was held. A
    lock the system holds frees itself however its process ends."""
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("w") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def _kept(file: Path, text: str) -> bool:
    """Whether `text` could be kept as `file`; a full or unwritable disk never stops a GPU being ended."""
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
    except OSError:
        log.exception("Couldn't keep %s", file)
        return False
    return True


async def _stopped_as_at_ctrl_c[T](work: Coroutine[Any, Any, T]) -> T:
    """`work`'s answer; or, when the terminate or hang-up signal comes first, `work` cancelled, as Ctrl-C cancels it,
    and KeyboardInterrupt raised once it has ended. Only the main thread can be sent a signal; elsewhere it is `work`
    alone."""
    if threading.current_thread() is not threading.main_thread():
        return await work
    loop = asyncio.get_running_loop()
    task = asyncio.create_task(work)
    stop_signals = (signal.SIGTERM, signal.SIGHUP)
    earlier_handlers = {stop_signal: signal.getsignal(stop_signal) for stop_signal in stop_signals}
    stopped = False

    def stop() -> None:
        # Cancelled once, so a second cancel never cuts short the ending of its GPU: `uv run` passes on a stop its
        # process group was sent too, so one stop can come twice.
        nonlocal stopped
        if not stopped:
            stopped = True
            task.cancel()

    for stop_signal in stop_signals:
        loop.add_signal_handler(stop_signal, stop)
    try:
        return await task
    except asyncio.CancelledError:
        if stopped:
            raise KeyboardInterrupt from None
        raise
    finally:
        for stop_signal, handler in earlier_handlers.items():
            loop.remove_signal_handler(stop_signal)
            signal.signal(stop_signal, handler)
