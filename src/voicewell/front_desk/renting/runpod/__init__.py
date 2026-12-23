"""Renting's RunPod port: the one way the app rents and ends GPUs. Its adapter, its fake and the
owner's command over it sit beside it."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Protocol

__all__ = [
    "SESSION",
    "BenchmarkJob",
    "Card",
    "GpuState",
    "Refused",
    "RentedFor",
    "RunPod",
]


@dataclass(frozen=True)
class Card:
    """A Card: one kind of GPU on RunPod's own Secure machines, which a GPU is rented on."""

    # RunPod's own name for the kind, such as "NVIDIA RTX A4000".
    name: str
    # What a GPU on it costs an hour, in dollars, as RunPod charges, the disk it is rented with included.
    dollars_per_hour: Decimal
    # Its GPU's memory, in GB, which decides which builds of hearing it holds.
    memory_gb: int
    # Who made it, by RunPod's name for its maker, such as "NVIDIA".
    maker: str

    def written(self) -> dict[str, str]:
        """The Card as it is written down wherever it is kept or sent: fields that may sit beside others in one record,
        and read back whole, to the cent."""
        return {
            "card": self.name,
            "dollars_per_hour": str(self.dollars_per_hour),
            "memory_gb": str(self.memory_gb),
            "maker": self.maker,
        }

    @staticmethod
    def read(written: Mapping[str, Any]) -> "Card":
        """The Card `written` gives, as a Card is written down, whatever else is written beside it."""
        # Older kept hearings wrote no memory, and nothing reads a kept hearing's Card's memory, so 0 stands in.
        # Older ones wrote no maker either, and every Card rented then was NVIDIA's.
        return Card(
            written["card"],
            Decimal(written["dollars_per_hour"]),
            int(written.get("memory_gb", 0)),
            written.get("maker", "NVIDIA"),
        )


@dataclass(frozen=True)
class Session:
    """Whom a session's GPU is rented for: a session, any of them, as each runs on a GPU of its own."""


@dataclass(frozen=True)
class BenchmarkJob:
    """Whom a Benchmark job's GPU is rented for: the Benchmark job named `name`, a short name of letters, digits and dashes."""

    name: str


# Whom a GPU is rented for: a session or a named Benchmark job, never both, so ending one's GPUs never ends the other's.
type RentedFor = Session | BenchmarkJob
SESSION = Session()


@dataclass(frozen=True)
class NotVoicewells:
    """Whom a GPU rented on the account outside the app is for: nothing of Voicewell's, such as one the owner rented on
    RunPod's website."""


NOT_VOICEWELLS = NotVoicewells()

# Whom a GPU is for is marked in its name on RunPod, so the account's other GPUs are never taken for the app's, nor a
# Benchmark job's for a session's.
_SESSION_GPU_NAME = "voicewell"
_BENCHMARK_JOB_GPU_NAME = "voicewell-benchmark"


class Refused(Exception):
    """RunPod refused a request outright, for the reason it gave, which this exception says; nothing was rented."""


def rental_name(rented_for: RentedFor) -> str:
    """The name a GPU is rented with on RunPod, marking whom it is for."""
    match rented_for:
        case Session():
            return _SESSION_GPU_NAME
        case BenchmarkJob(job):
            return f"{_BENCHMARK_JOB_GPU_NAME}-{job}"


def rented_for(name: str) -> RentedFor | NotVoicewells:
    """Whom the GPU rented on RunPod with the name `name` is for, as `rental_name` named it."""
    if name == _SESSION_GPU_NAME:
        return SESSION
    if name.startswith(f"{_BENCHMARK_JOB_GPU_NAME}-"):
        return BenchmarkJob(name.removeprefix(f"{_BENCHMARK_JOB_GPU_NAME}-"))
    return NOT_VOICEWELLS


class GpuState(StrEnum):
    """Where a rented GPU is: waiting for a machine, starting on one, running, or stopped. A stopped one, which may have
    failed, no longer runs but still bills until it is ended."""

    WAITING = "waiting"
    STARTING = "starting"
    RUNNING = "running"
    STOPPED = "stopped"


@dataclass(frozen=True)
class RentedGpu:
    """One GPU rented on the account and not yet ended, of the kind RunPod names `card`, costing `dollars_per_hour`, its
    disk included."""

    gpu: str
    rented_for: RentedFor | NotVoicewells
    state: GpuState
    card: str
    dollars_per_hour: Decimal
    rented_at: datetime


class RunPod(Protocol):
    """RunPod, as Renting uses it. Every GPU it rents is on a Secure machine and runs RunPod's template."""

    async def cards(self) -> list[Card]:
        """Every Card RunPod offers now, with its price, in no particular order."""
        ...

    async def rent_to_run(
        self,
        card: Card,
        rented_for: RentedFor,
        command: str,
        environment: Mapping[str, str],
        stop_at: datetime,
    ) -> str | None:
        """A new GPU on `card` for `rented_for`, or None if none is free, running `command` with `environment`, deleted
        when it ends and stopped by RunPod at `stop_at`. Raises Refused if RunPod does."""
        ...

    async def rented(self) -> list[RentedGpu]:
        """Every GPU rented on the account and not yet ended, stopped ones too, whoever rented it, in no particular
        order. One missing is gone. Raises Refused, with RunPod's reason, when it refuses the account's key."""
        ...

    async def log(self, gpu: str) -> str | None:
        """The last lines of the GPU's System and Container logs, each marked "System: " or "Container: ", read in a few
        seconds at most; None when RunPod gives none. Raises Refused when RunPod refuses the account's key."""
        ...

    async def end(self, gpu: str) -> None:
        """Ends the GPU named `gpu`, so it is billed no more. Ending a GPU that has already ended succeeds."""
        ...
