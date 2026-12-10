"""The RunPod port's one fake, for tests (ADR 150)."""

import itertools
import traceback
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from voicewell.clock import Clock
from voicewell.renting.card import Card
from voicewell.renting.runpod import (
    PODS_ADDRESS,
    BenchJob,
    GpuState,
    LineStatus,
    Refused,
    RentedFor,
    RentedGpu,
    rental_name,
    rented_for,
)


@dataclass(frozen=True)
class StartUp:
    """The start-up command a GPU was rented to run as it boots, and that command's environment variables."""

    command: str
    environment: Mapping[str, str]


@dataclass
class QueuedRequest:
    """A request waiting in RunPod's line for a GPU on `card` for `job` until `expires_at`, where it is in its life, with
    its GPU's name once DEPLOYED, and whom RunPod emails as it moves. The fake never fails one."""

    card: Card
    job: BenchJob
    start_up: StartUp
    expires_at: datetime
    notify_email: str
    status: LineStatus = LineStatus.QUEUED
    gpu: str | None = None


@dataclass
class _Gpu:
    """One GPU the fake has rented: on which Card, with what name on RunPod, marking whom it is for, when, its state,
    and, once it has ended, how many GPUs had ended before it."""

    card: Card
    runpod_name: str
    rented_at: datetime
    state: GpuState = GpuState.RUNNING
    ended_after: int | None = None


class FakeRunPod:
    """A RunPod that offers the Cards it is given, has any number of GPUs of each free unless `has_free` says
    otherwise, and rents in no time, on `clock`.

    It names its GPUs gpu-1, gpu-2 and so on, in the order they were rented, and rents each with the name on RunPod
    that marks whom it is for, by the RunPod port's one rule, which `rented` reads back. Every GPU it lists is running
    unless `has_state` says otherwise.
    `running` holds every GPU rented and not yet ended, sessions' and Bench jobs' alike, and any `rented_outside` it,
    by its name, with the Card it is on, and `ended` every GPU rented and since ended, in the order they were ended.
    `started_with` holds the start-up command and environment each GPU rented to run one was rented with, by its
    name; such a GPU boots only when `boot` says, running its start-up as `boots_as` says. `queued` holds every
    request that waited in line, by its name, queued-1, queued-2 and so on; it moves only when `checks_its_queue` says.
    A running GPU's Runpod log reads as `has_runpod_log` set it, or else as a System line and a Container line naming
    it; an ended or unknown GPU has none.
    """

    def __init__(self, cards: list[Card], clock: Clock) -> None:
        self._cards = cards
        self.clock = clock
        self._names = (f"gpu-{number}" for number in itertools.count(1))
        # Every GPU ever rented, by its name, in the order rented.
        self._gpus: dict[str, _Gpu] = {}
        # How many GPUs of each Card, by its name, may run at once, where `has_free` limits it.
        self._free: dict[str, int] = {}
        self.started_with: dict[str, StartUp] = {}
        self._start_up: Callable[[Mapping[str, str]], None] = lambda _environment: None
        self._booted: set[str] = set()
        self.queued: dict[str, QueuedRequest] = {}
        self._refuses: str | None = None
        self._runpod_logs: dict[str, str] = {}

    @property
    def running(self) -> dict[str, Card]:
        return {name: gpu.card for name, gpu in self._gpus.items() if gpu.ended_after is None}

    @property
    def ended(self) -> dict[str, Card]:
        ended = sorted((after, name) for name, gpu in self._gpus.items() if (after := gpu.ended_after) is not None)
        return {name: self._gpus[name].card for _, name in ended}

    def boots_as(self, start_up: Callable[[Mapping[str, str]], None]) -> None:
        """From now on, a GPU rented to run a start-up command runs it, when it boots, as `start_up`, in this process,
        given the command's environment and RUNPOD_POD_ID, the GPU's name, as RunPod gives every GPU."""
        self._start_up = start_up

    def boot(self) -> None:
        """Boots every GPU rented to run a start-up command that is running and hasn't yet booted, one after another,
        each running its start-up as `boots_as` says; a start-up that fails prints its failure, as on a GPU, and the
        next boots."""
        for gpu, start_up in self.started_with.items():
            if gpu in self.running and gpu not in self._booted:
                self._booted.add(gpu)
                try:
                    self._start_up({**start_up.environment, "RUNPOD_POD_ID": gpu})
                except Exception:  # noqa: BLE001 - a start-up's failure is what it printed, as on a GPU.
                    traceback.print_exc()

    def has_free(self, card: Card, gpus: int) -> None:
        """From now on, only `gpus` GPUs on `card` may run at once; renting another answers that none is free."""
        self._free[card.name] = gpus

    async def cards(self) -> list[Card]:
        return list(self._cards)

    def rented_outside(self, card: Card, runpod_name: str) -> str:
        """Has a GPU on `card` running from now on, rented on the account other than through `rent`, with the name
        `runpod_name` on RunPod: by an earlier version of the app, as it named its GPUs, or by the owner on RunPod's
        website. Returns its name."""
        gpu = next(self._names)
        self._gpus[gpu] = _Gpu(card, runpod_name, self.clock.now())
        return gpu

    async def rent(self, card: Card, rented_for: RentedFor) -> str | None:
        return self._rent(card, rented_for)

    def _rent(self, card: Card, rented_for: RentedFor) -> str | None:
        if card.name in self._free and list(self.running.values()).count(card) >= self._free[card.name]:
            return None
        gpu = next(self._names)
        self._gpus[gpu] = _Gpu(card, rental_name(rented_for), self.clock.now())
        return gpu

    def has_state(self, gpu: str, state: GpuState) -> None:
        """From now on, the GPU named `gpu` is listed in `state`."""
        self._gpus[gpu].state = state

    def refuses(self, reason: str) -> None:
        """From now on, refuses every request to queue, to list what is rented or to read a Runpod log, for `reason`,
        as RunPod refuses a wrong key."""
        self._refuses = reason

    def checks_its_queue(self) -> None:
        """Goes through every waiting request once, as RunPod does about every five minutes: one whose time has come
        expires, and one whose Card has a GPU free is rented, its GPU then waiting to boot."""
        for request in self.queued.values():
            if request.status != LineStatus.QUEUED:
                continue
            if self.clock.now() >= request.expires_at:
                request.status = LineStatus.EXPIRED
            elif (gpu := self._rent(request.card, request.job)) is not None:
                request.status, request.gpu = LineStatus.DEPLOYED, gpu
                self.started_with[gpu] = request.start_up

    async def queue_to_run(
        self,
        card: Card,
        job: BenchJob,
        command: str,
        environment: Mapping[str, str],
        expires_at: datetime,
        notify_email: str,
        show: Callable[[Mapping[str, Any]], None],
    ) -> None:
        start_up = StartUp(command, {**environment, PODS_ADDRESS: "https://runpod.fake/pods"})
        show(
            {
                "name": rental_name(job),
                "gpu": {"id": card.name},
                "cmd": [command],
                "env": dict(start_up.environment),
                "queue": {"expiresAt": expires_at.isoformat(timespec="seconds"), "notifyEmail": notify_email},
            }
        )
        if self._refuses is not None:
            raise Refused(self._refuses)
        # As RunPod, it rents at once when it can, and only otherwise keeps the request waiting.
        if (gpu := self._rent(card, job)) is not None:
            self.started_with[gpu] = start_up
            return
        self.queued[f"queued-{len(self.queued) + 1}"] = QueuedRequest(card, job, start_up, expires_at, notify_email)

    async def rented(self) -> list[RentedGpu]:
        if self._refuses is not None:
            raise Refused(self._refuses)
        # Whom each is for is read from its name on RunPod, by the one rule the adapter reads it by.
        return [
            RentedGpu(name, rented_for(gpu.runpod_name), gpu.state, gpu.card, gpu.rented_at)
            for name, gpu in self._gpus.items()
            if gpu.ended_after is None
        ]

    def has_runpod_log(self, gpu: str, log: str) -> None:
        """From now on, the Runpod log of the GPU named `gpu` reads `log` while it runs."""
        self._runpod_logs[gpu] = log

    async def log(self, gpu: str) -> str | None:
        if self._refuses is not None:
            raise Refused(self._refuses)
        if gpu not in self.running:
            return None
        return self._runpod_logs.get(
            gpu, f"System: {gpu} pulled RunPod's template and started its container\nContainer: {gpu} is up\n"
        )

    async def end(self, gpu: str) -> None:
        if gpu in self.running:
            self._gpus[gpu].ended_after = len(self.ended)
