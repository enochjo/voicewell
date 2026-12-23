"""The RunPod port's one fake, for tests."""

import itertools
import traceback
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

import httpx2

from voicewell.front_desk.renting.runpod import (
    Card,
    GpuState,
    RentedFor,
    RentedGpu,
    rental_name,
    rented_for,
)
from voicewell.shared.clock import Clock


@dataclass(frozen=True)
class StartUp:
    """The start-up command a GPU was rented to run as it boots, and that command's environment variables."""

    command: str
    environment: Mapping[str, str]


@dataclass
class _Gpu:
    """One GPU on the fake: on which Card, with what name on RunPod, marking whom it is for, when it was rented, when
    RunPod is to stop it, if ever, its state, and, once it has ended, how many GPUs had ended before it."""

    card: Card
    runpod_name: str
    rented_at: datetime
    stop_at: datetime | None
    state: GpuState = GpuState.RUNNING
    ended_after: int | None = None


class FakeRunPod:
    """A RunPod for tests, on `clock`, offering the Cards it is given, any number of each free unless told otherwise. Its
    GPUs are gpu-1, gpu-2 and so on, running until told otherwise or their stop. One boots only when told, and ends with
    its start-up. While `unreachable` every ask fails, and while it `lists_none` it says none is rented; all run on."""

    def __init__(self, cards: list[Card], clock: Clock) -> None:
        self._cards = cards
        self.clock = clock
        self.unreachable = False
        self.lists_none = False
        self._names = (f"gpu-{number}" for number in itertools.count(1))
        # Every GPU ever rented, by its name, in the order rented.
        self._gpus: dict[str, _Gpu] = {}
        # How many GPUs of each Card, by its name, may run at once, where `has_free` limits it.
        self._free: dict[str, int] = {}
        self.started_with: dict[str, StartUp] = {}
        self._start_up: Callable[[Mapping[str, str]], None] = lambda _environment: None
        self._booted: set[str] = set()
        self._renting_answered_in = 0.0

    @property
    def running(self) -> dict[str, Card]:
        return {name: gpu.card for name, gpu in self._gpus.items() if gpu.ended_after is None}

    @property
    def ended(self) -> dict[str, Card]:
        ended = sorted((after, name) for name, gpu in self._gpus.items() if (after := gpu.ended_after) is not None)
        return {name: self._gpus[name].card for _, name in ended}

    def answers_renting_in(self, seconds: float) -> None:
        """From now on, whoever rents a GPU is told so only `seconds` after it is rented."""
        self._renting_answered_in = seconds

    def boots_as(self, start_up: Callable[[Mapping[str, str]], None]) -> None:
        """From now on, a GPU rented runs its start-up command, when it boots, as `start_up`, in this process,
        given the command's environment and RUNPOD_POD_ID, the GPU's name, as RunPod gives every GPU."""
        self._start_up = start_up

    def boot(self) -> None:
        """Boots, in turn, every running GPU rented that hasn't yet booted, then ends it. A
        start-up that fails prints its failure, as on a GPU, and its GPU is ended all the same."""
        for gpu, start_up in self.started_with.items():
            if gpu in self.running and gpu not in self._booted:
                self._booted.add(gpu)
                try:
                    self._start_up({**start_up.environment, "RUNPOD_POD_ID": gpu})
                except Exception:  # noqa: BLE001 - a start-up's failure is what it printed, as on a GPU.
                    traceback.print_exc()
                self.exits(gpu)

    def exits(self, gpu: str) -> None:
        """The program on the GPU named `gpu` ends: RunPod deletes the GPU if the app rented it
        and not yet stopped at its stop, and otherwise leaves it rented, as a stop never deletes a GPU."""
        rented = self._gpus[gpu]
        if self._past_its_stop(rented):
            return
        if gpu in self.started_with:
            self._ended(gpu)

    def has_free(self, card: Card, gpus: int) -> None:
        """From now on, only `gpus` GPUs on `card` may run at once; renting another answers that none is free."""
        self._free[card.name] = gpus

    def _reached(self) -> None:
        if self.unreachable:
            raise httpx2.ConnectError("RunPod can't be reached")

    async def cards(self) -> list[Card]:
        self._reached()
        return list(self._cards)

    def has_state(self, gpu: str, state: GpuState) -> None:
        """From now on, the GPU named `gpu` is listed in `state`."""
        self._gpus[gpu].state = state

    async def rent_to_run(
        self,
        card: Card,
        rented_for: RentedFor,
        command: str,
        environment: Mapping[str, str],
        stop_at: datetime,
    ) -> str | None:
        self._reached()
        start_up = StartUp(command, dict(environment))
        name = rental_name(rented_for)
        if card.name in self._free and list(self.running.values()).count(card) >= self._free[card.name]:
            return None
        gpu = next(self._names)
        self._gpus[gpu] = _Gpu(card, name, self.clock.now(), stop_at)
        self.started_with[gpu] = start_up
        if self._renting_answered_in:
            await self.clock.sleep(self._renting_answered_in)
        return gpu

    async def rented(self) -> list[RentedGpu]:
        self._reached()
        # Whom each is for is read from its name on RunPod, by the one rule the adapter reads it by.
        return [
            RentedGpu(
                name,
                rented_for(gpu.runpod_name),
                self._state(gpu),
                gpu.card.name,
                gpu.card.dollars_per_hour,
                gpu.rented_at,
            )
            for name, gpu in self._gpus.items()
            if gpu.ended_after is None and not self.lists_none
        ]

    def _state(self, gpu: _Gpu) -> GpuState:
        """The state `gpu` is listed in: stopped once the clock reaches when RunPod was to stop it, else as set."""
        return GpuState.STOPPED if self._past_its_stop(gpu) else gpu.state

    def has_stopped(self, gpu: str) -> bool:
        """Whether RunPod stopped the GPU named `gpu` at its stop, so nothing on it runs."""
        return self._past_its_stop(self._gpus[gpu])

    def _past_its_stop(self, gpu: _Gpu) -> bool:
        return gpu.stop_at is not None and self.clock.now() >= gpu.stop_at

    async def log(self, gpu: str) -> str | None:
        if gpu not in self.running:
            return None
        return f"System: {gpu} pulled RunPod's template and started its container\nContainer: {gpu} is up\n"

    async def end(self, gpu: str) -> None:
        self._reached()
        self._ended(gpu)

    def _ended(self, gpu: str) -> None:
        """Ends the GPU named `gpu`, if it is still rented."""
        if gpu in self.running:
            self._gpus[gpu].ended_after = len(self.ended)
