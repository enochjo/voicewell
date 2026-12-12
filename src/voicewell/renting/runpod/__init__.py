"""Renting's RunPod port: the one way the app rents and ends GPUs. Its adapter and its fake sit beside it."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from voicewell.renting.card import Card

__all__ = ["SESSION", "BenchJob", "GpuState", "NotVoicewells", "Refused", "RentedGpu", "RunPod", "Session"]


@dataclass(frozen=True)
class Session:
    """Whom a session's GPU is rented for: a session, any of them, as each runs on a GPU of its own."""


@dataclass(frozen=True)
class BenchJob:
    """Whom a Bench job's GPU is rented for: the Bench job named `name`, a short name of letters, digits and dashes."""

    name: str


# Whom a GPU is rented for: a session or a named Bench job, never both, so ending one's GPUs never ends the other's.
type RentedFor = Session | BenchJob
SESSION = Session()


@dataclass(frozen=True)
class NotVoicewells:
    """Whom a GPU rented on the account outside the app is for: nothing of Voicewell's, such as one the owner rented on
    RunPod's website."""


NOT_VOICEWELLS = NotVoicewells()

# Whom a GPU is for is marked in its name on RunPod, as every version of the app has marked it, so the account's other
# GPUs are never taken for the app's, nor a Bench job's for a session's.
_SESSION_GPU_NAME = "voicewell"
_BENCH_JOB_GPU_NAME = "voicewell-bench"


class Refused(Exception):
    """RunPod refused a request outright, for the reason it gave, which this exception says; nothing was rented."""


def rental_name(rented_for: RentedFor) -> str:
    """The name a GPU is rented with on RunPod, marking whom it is for."""
    match rented_for:
        case Session():
            return _SESSION_GPU_NAME
        case BenchJob(job):
            return f"{_BENCH_JOB_GPU_NAME}-{job}"


def rented_for(name: str) -> RentedFor | NotVoicewells:
    """Whom the GPU rented on RunPod with the name `name` is for, as any version of the app has named it. A Bench run's
    GPU named before Bench jobs had names is the Bench job with the empty name."""
    if name == _SESSION_GPU_NAME:
        return SESSION
    # The plain name is a Bench run's from before Bench jobs had names; one was found still billing on the account.
    if name == _BENCH_JOB_GPU_NAME or name.startswith(f"{_BENCH_JOB_GPU_NAME}-"):
        return BenchJob(name.removeprefix(_BENCH_JOB_GPU_NAME).removeprefix("-"))
    return NOT_VOICEWELLS


class GpuState(StrEnum):
    """Where a rented GPU is: waiting for a machine, starting on one, running, or stopped, which no longer runs but
    still bills for its disk until it is ended."""

    WAITING = "waiting"
    STARTING = "starting"
    RUNNING = "running"
    STOPPED = "stopped"


@dataclass(frozen=True)
class RentedGpu:
    """One GPU rented on the account and not yet ended."""

    gpu: str
    rented_for: RentedFor | NotVoicewells
    state: GpuState
    card: Card
    rented_at: datetime


class RunPod(Protocol):
    """RunPod, as Renting uses it. Every GPU it rents is on a Secure machine and runs RunPod's template."""

    async def cards(self) -> list[Card]:
        """Every Card RunPod offers now, with its price, in no particular order."""
        ...

    async def rent(self, card: Card, rented_for: RentedFor, stop_at: datetime) -> str | None:
        """Starts one GPU on `card` and returns its name, never used before, or None, renting nothing, if none is free.
        RunPod stops it at `stop_at`, usually within 90 s, whatever the app does; stopped, it bills no compute."""
        ...

    async def rent_to_run(
        self,
        card: Card,
        job: BenchJob,
        command: str,
        environment: Mapping[str, str],
        stop_at: datetime,
        show: Callable[[Mapping[str, Any]], None],
    ) -> str | None:
        """Rents a GPU for `job`, returning its name or None, that runs `command` with `environment` set as it boots and
        is deleted when it ends. `show` gets the request first. Raises Refused, renting nothing, if RunPod refuses."""
        ...

    async def rented(self) -> list[RentedGpu]:
        """Every GPU rented on the account and not yet ended, stopped ones too, whoever rented it, in no particular
        order. Raises Refused, with RunPod's reason, when RunPod refuses the account's key."""
        ...

    async def log(self, gpu: str) -> str | None:
        """The last lines of the GPU's System and Container logs, each marked "System: " or "Container: ", read in a few
        seconds at most; None when RunPod gives none. Raises Refused when RunPod refuses the account's key."""
        ...

    async def end(self, gpu: str) -> None:
        """Ends the GPU named `gpu`, so it is billed no more. Ending a GPU that has already ended succeeds."""
        ...
