"""The RunPod port's one fake, for tests (ADR 150)."""

import itertools
import traceback
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from voicewell.clock import Clock
from voicewell.renting.card import Card
from voicewell.renting.runpod import PODS_ADDRESS, BenchJob, RentedFor, is_a_sessions, rental_name


@dataclass(frozen=True)
class StartUp:
    """The start-up command a GPU was rented to run as it boots, and that command's environment variables."""

    command: str
    environment: Mapping[str, str]


@dataclass
class _Gpu:
    """One GPU the fake has rented: on which Card, with what name on RunPod, marking whom it is for, and, once it has
    ended, how many GPUs had ended before it."""

    card: Card
    runpod_name: str
    ended_after: int | None = None


class FakeRunPod:
    """A RunPod that offers the Cards it is given, has any number of GPUs of each free unless `has_free` says
    otherwise, and rents in no time, on `clock`.

    It names its GPUs gpu-1, gpu-2 and so on, in the order they were rented, and rents each with the name on RunPod
    that marks whom it is for, by the RunPod port's one rule, which `rented_for_sessions` reads back. `running` holds
    every GPU rented and not yet ended, sessions' and Bench jobs' alike, and any `left_running_by_an_earlier_version`,
    by its name, with the Card it is on, and `ended` every GPU rented and since ended, in the order they were ended.
    `started_with` holds the start-up command and environment each GPU rented to run one was rented with, by its
    name; such a GPU boots only when `boot` says, running its start-up as `boots_as` says.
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

    def left_running_by_an_earlier_version(self, card: Card, runpod_name: str) -> str:
        """Has a GPU on `card` running from now on, rented with the name `runpod_name` on RunPod, as an earlier version
        of the app named the GPUs it rented, and returns its name."""
        gpu = next(self._names)
        self._gpus[gpu] = _Gpu(card, runpod_name)
        return gpu

    async def rent(self, card: Card, rented_for: RentedFor) -> str | None:
        if card.name in self._free and list(self.running.values()).count(card) >= self._free[card.name]:
            return None
        gpu = next(self._names)
        self._gpus[gpu] = _Gpu(card, rental_name(rented_for))
        return gpu

    async def rent_to_run(self, card: Card, job: BenchJob, command: str, environment: Mapping[str, str]) -> str | None:
        gpu = await self.rent(card, job)
        if gpu is not None:
            self.started_with[gpu] = StartUp(command, {**environment, PODS_ADDRESS: "https://runpod.fake/pods"})
        return gpu

    async def rented_for_sessions(self) -> set[str]:
        # Read from each GPU's name on RunPod, by the one rule the adapter reads it by.
        return {name for name, gpu in self._gpus.items() if gpu.ended_after is None and is_a_sessions(gpu.runpod_name)}

    async def end(self, gpu: str) -> None:
        if gpu in self.running:
            self._gpus[gpu].ended_after = len(self.ended)
