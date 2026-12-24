"""The RunPod port: all Voicewell asks of RunPod, where it rents its GPUs."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

__all__ = ["Card", "GpuState", "Refused", "RentedGpu", "RunPod", "RunPodFailed", "filled_in_by_runpod"]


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


class GpuState(StrEnum):
    """Where a rented GPU is: waiting for a machine, starting on one, running, or stopped. A stopped one, which may have
    failed, no longer runs but still bills until it is ended."""

    WAITING = "waiting"
    STARTING = "starting"
    RUNNING = "running"
    STOPPED = "stopped"


@dataclass(frozen=True)
class RentedGpu:
    """One GPU rented on the account and not yet ended."""

    # RunPod's own id for it.
    gpu: str
    # The name it was rented with, which RunPod lets several share.
    name: str
    state: GpuState
    # Its Card's name.
    card: str
    # Its disk included.
    dollars_per_hour: Decimal
    rented_at: datetime


class RunPodFailed(Exception):
    """RunPod couldn't be reached, or failed the ask, or gave no answer that can be read, so what it did isn't known."""


class Refused(RunPodFailed):
    """RunPod refused the ask outright, as with a wrong key, so did nothing. It holds the reason RunPod gave."""


def filled_in_by_runpod(secret: str) -> str:
    """The value of a GPU's setting that RunPod fills in, as the GPU starts, with its account's secret named `secret`, so
    no ask holds the secret itself."""
    # docs.runpod.io/pods/templates/secrets
    return f"{{{{ RUNPOD_SECRET_{secret} }}}}"


class RunPod(Protocol):
    """RunPod, as Voicewell uses it. Every ask raises RunPodFailed when it isn't answered, and Refused when refused."""

    async def cards(self) -> list[Card]:
        """Every Card RunPod offers now, with its price, in no particular order."""
        ...

    async def rent(
        self, name: str, card: Card, start_script: str, settings: Mapping[str, str], stop_at: datetime
    ) -> str | None:
        """The id of a new GPU on `card`, or None if none is free, running `start_script` with `settings` set, deleted
        when that ends and only stopped, still billing, if it runs until `stop_at`."""
        ...

    async def rented(self) -> list[RentedGpu]:
        """Every GPU rented on the account and not yet ended, stopped ones too, whoever rented it, in no particular
        order. It may leave one out for a moment."""
        ...

    async def log(self, gpu: str) -> str | None:
        """The last lines of the GPU's System and Container logs, each marked "System: " or "Container: ", read in a few
        seconds at most; None when RunPod gives none."""
        ...

    async def end(self, gpu: str) -> None:
        """Ends the GPU whose id is `gpu`, so it is billed no more. Ending one already gone succeeds."""
        ...
