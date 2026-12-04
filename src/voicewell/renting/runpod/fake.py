"""The RunPod port's one fake, for tests (ADR 150)."""

import asyncio
import itertools
import re
import traceback
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from voicewell.clock import Clock
from voicewell.renting.card import Card
from voicewell.renting.runpod import Ran, RentedFor, rental_name, rented_for_by_name

# How long every command takes on a fake GPU, in seconds of the fake's clock.
COMMAND_SECONDS = 60
# How many of the event loop's turns reading a Runpod log takes, enough for a stop sent as it starts to land during it.
READ_TURNS = 20
# How a command sets its GPU to stop itself, from its own side, after a number of seconds, as RunPod documents
# scheduling a stop from inside a GPU (docs.runpod.io/pods/manage-pods, "Stop a Pod").
_STOPS_ITSELF = re.compile(r'sleep (\d+); runpodctl pod stop "\$RUNPOD_POD_ID"')


class NeverEnds(Exception):
    """Raised by the program a fake GPU's command runs as, to stand for a command that never ends on its own."""


@dataclass
class _Gpu:
    """One GPU the fake has rented: on which Card, with what name on RunPod, marking whom it is for, when, and when it
    ended and how many GPUs had ended before it, once it has."""

    card: Card
    runpod_name: str
    rented_at: datetime
    ended_at: datetime | None = None
    ended_after: int = 0


class FakeRunPod:
    """A RunPod that offers the Cards it is given, has any number of GPUs of each free unless `has_free` says
    otherwise, and rents in no time, on `clock`, unless `answers_rentals_after` says otherwise.

    Every command run on a GPU it has running takes a minute on `clock`, commands started together on several GPUs
    running side by side; it succeeds and prints nothing, unless `runs_commands_as` says otherwise. Each GPU is
    billed its Card's price for the time from its rental to its end, or to now while it runs, on `clock`, and
    RunPod's billing day is the day on `clock`, in UTC.

    It names its GPUs gpu-1, gpu-2 and so on, in the order they were rented, and rents each with the name on RunPod
    that marks whom it is for, by the RunPod port's one rule, which `rented` reads back. `running` holds every GPU
    rented and not yet ended, sessions' and Bench jobs' alike, and any `left_running_by_an_earlier_version`, by its
    name, with the Card it is on, and `ended` every GPU rented and since ended, in the order they were ended.
    `stops_itself_at` holds when each GPU whose command set it to stop itself, as RunPod documents, will stop, by its
    name.

    Each GPU's Runpod log reads as a System line and a Container line naming it, unless `has_runpod_log` says
    otherwise, and is lost once it is ended; `cant_read_runpod_log` makes one GPU's unreadable, and
    `reads_runpod_logs_while` has something happen while one is read. `rents_while` has something happen while a GPU
    is rented, and `cant_run_on` makes running a command on one GPU fail.
    """

    def __init__(self, cards: list[Card], clock: Clock) -> None:
        self._cards = cards
        self.clock = clock
        self._names = (f"gpu-{number}" for number in itertools.count(1))
        # Every GPU ever rented, by its name, in the order rented.
        self._gpus: dict[str, _Gpu] = {}
        # How many GPUs of each Card, by its name, may run at once, where `has_free` limits it.
        self._free: dict[str, int] = {}
        self._answers_after = 0.0
        self._posted_until: datetime | None = None
        # Each GPU's Runpod log where a test set one, by the GPU's name, and the GPUs whose Runpod log can't be read.
        self._runpod_logs: dict[str, str] = {}
        self._unreadable_runpod_logs: set[str] = set()
        self._while_reading_runpod_log: Callable[[str], None] = lambda _gpu: None
        self._while_renting: Callable[[], None] = lambda: None
        self._cant_run_on: set[str] = set()
        self.stops_itself_at: dict[str, datetime] = {}
        self._program: Callable[[Mapping[str, bytes], Mapping[str, str]], str | None] = lambda _files, _secrets: None

    @property
    def running(self) -> dict[str, Card]:
        return {name: gpu.card for name, gpu in self._gpus.items() if gpu.ended_at is None}

    @property
    def ended(self) -> dict[str, Card]:
        ended = sorted((gpu.ended_after, name) for name, gpu in self._gpus.items() if gpu.ended_at is not None)
        return {name: self._gpus[name].card for _, name in ended}

    def runs_commands_as(self, program: Callable[[Mapping[str, bytes], Mapping[str, str]], str | None]) -> None:
        """From now on, every command run on a GPU is `program`, run in this process but apart from its caller, as a GPU
        runs apart, given the command's files and secrets: it succeeds when `program` returns, printing what it returns,
        if anything, and fails, printing the failure, when it raises; and when it raises NeverEnds, the command is still
        running when the caller stops waiting for it."""
        self._program = program

    def answers_rentals_after(self, seconds: float) -> None:
        """From now on, each rental is answered `seconds` after it is asked for, on `clock`, and billed from the ask,
        as RunPod bills a GPU from its start."""
        self._answers_after = seconds

    def posts_billing_no_further(self) -> None:
        """From now on, RunPod's billing reads as it stands now, as RunPod posts its billing hours late (#78, #81)."""
        self._posted_until = self.clock.now()

    def has_runpod_log(self, gpu: str, log: str) -> None:
        """From now on, the Runpod log of the GPU named `gpu` reads `log` while it runs."""
        self._runpod_logs[gpu] = log

    def cant_read_runpod_log(self, gpu: str) -> None:
        """From now on, the Runpod log of the GPU named `gpu` can't be read."""
        self._unreadable_runpod_logs.add(gpu)

    def reads_runpod_logs_while(self, happening: Callable[[str], None]) -> None:
        """From now on, reading a GPU's Runpod log takes a moment, `happening` being called with the GPU's name as the
        read starts, as when the owner presses Ctrl-C then."""
        self._while_reading_runpod_log = happening

    def rents_while(self, happening: Callable[[], None]) -> None:
        """From now on, renting a GPU takes a moment of the event loop's turns, `happening` being called as the rental
        is asked for, before RunPod has the GPU, as when the owner presses Ctrl-C, or another remake starts, then."""
        self._while_renting = happening

    def cant_run_on(self, gpu: str) -> None:
        """From now on, running a command on the GPU named `gpu` fails before the command starts, raising
        ConnectionError, as when RunPod can't be reached."""
        self._cant_run_on.add(gpu)

    def has_free(self, card: Card, gpus: int) -> None:
        """From now on, only `gpus` GPUs on `card` may run at once; renting another answers that none is free."""
        self._free[card.name] = gpus

    async def cards(self) -> list[Card]:
        return list(self._cards)

    def left_running_by_an_earlier_version(self, card: Card, runpod_name: str) -> str:
        """Has a GPU on `card` running from now on, rented with the name `runpod_name` on RunPod, as an earlier version
        of the app named the GPUs it rented, and returns its name."""
        gpu = next(self._names)
        self._gpus[gpu] = _Gpu(card, runpod_name, self.clock.now())
        return gpu

    async def rent(self, card: Card, rented_for: RentedFor) -> str | None:
        self._while_renting()
        if card.name in self._free and list(self.running.values()).count(card) >= self._free[card.name]:
            return None
        gpu = next(self._names)
        self._gpus[gpu] = _Gpu(card, rental_name(rented_for), self.clock.now())
        # A moment of the event loop's turns, so a stop sent as the rental is asked for lands before RunPod answers.
        await asyncio.sleep(0)
        await self.clock.sleep(self._answers_after)
        return gpu

    async def run(
        self, gpu: str, files: Mapping[str, bytes], command: str, secrets: Mapping[str, str], for_at_most: float
    ) -> Ran | None:
        assert gpu in self.running, f"{gpu} isn't running"
        assert for_at_most >= COMMAND_SECONDS, "a fake GPU's command takes a minute"
        if gpu in self._cant_run_on:
            raise ConnectionError(f"RunPod couldn't be reached to run a command on {gpu}")
        started_at = self.clock.now()
        if stops_itself := _STOPS_ITSELF.search(command):
            self.stops_itself_at[gpu] = started_at + timedelta(seconds=int(stops_itself[1]))
        # Lets commands started at the same moment on other GPUs start before the clock moves on.
        await asyncio.sleep(0)
        await self._sleep_until(started_at + timedelta(seconds=COMMAND_SECONDS))
        try:
            # On a thread of its own, as a GPU's command runs apart from the program that started it.
            printed = await asyncio.to_thread(self._program, files, secrets)
        except NeverEnds:
            await self._sleep_until(started_at + timedelta(seconds=for_at_most))
            return None
        except Exception:  # noqa: BLE001 - a command's failure is its exit code and what it printed, as on a GPU.
            return Ran(1, traceback.format_exc())
        return Ran(0, printed or "")

    async def rented(self) -> dict[str, RentedFor]:
        # Read from each GPU's name on RunPod, by the one rule the adapter reads it by.
        return {
            name: rented_for
            for name, gpu in self._gpus.items()
            if gpu.ended_at is None and (rented_for := rented_for_by_name(gpu.runpod_name)) is not None
        }

    async def runpod_log(self, gpu: str) -> str | None:
        self._while_reading_runpod_log(gpu)
        # A moment of the event loop's turns, not the clock's, so a stop sent as the read starts lands during it.
        for _ in range(READ_TURNS):
            await asyncio.sleep(0)
        if gpu not in self.running or gpu in self._unreadable_runpod_logs:
            return None
        return self._runpod_logs.get(
            gpu, f"System: {gpu} pulled RunPod's template and started its container\nContainer: {gpu} is up\n"
        )

    async def end(self, gpu: str) -> None:
        if gpu in self.running:
            self._gpus[gpu].ended_after = len(self.ended)
            self._gpus[gpu].ended_at = self.clock.now()

    async def spent(self, gpu: str) -> Decimal:
        return self._billed(gpu, self._gpus[gpu].rented_at)

    async def charged_today(self) -> Decimal:
        midnight = self.clock.now().replace(hour=0, minute=0, second=0, microsecond=0)
        return sum((self._billed(gpu, midnight) for gpu in self._gpus), Decimal(0))

    async def _sleep_until(self, moment: datetime) -> None:
        """Sleeps on `clock` until `moment`, unless another GPU's command already moved it past."""
        await self.clock.sleep(max(0.0, (moment - self.clock.now()).total_seconds()))

    def _billed(self, gpu: str, since: datetime) -> Decimal:
        """What the GPU named `gpu` has been billed for its time since `since`, in dollars."""
        rented = self._gpus[gpu]
        start = max(rented.rented_at, since)
        until = rented.ended_at or self.clock.now()
        if self._posted_until is not None:
            until = min(until, self._posted_until)
        seconds = max((until - start).total_seconds(), 0)
        return rented.card.dollars_per_hour * Decimal(seconds) / 3600
