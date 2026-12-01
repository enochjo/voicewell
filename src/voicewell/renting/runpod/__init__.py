"""Renting's RunPod port: the one way the app rents and ends GPUs (ADR 39). Its adapter and its fake sit beside it."""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class Card:
    """One kind of GPU on RunPod's own Secure machines."""

    # RunPod's own name for the kind, such as "NVIDIA RTX A4000".
    name: str
    # What a GPU on it costs an hour, in dollars, as RunPod charges, the disk it is rented with included.
    dollars_per_hour: Decimal


@dataclass(frozen=True)
class Session:
    """Whom a session's GPU is rented for: a session, any of them, as each runs on a GPU of its own (ADR 26)."""


@dataclass(frozen=True)
class BenchJob:
    """Whom a Bench job's GPU is rented for: the Bench job named `name`, a short name of letters and digits."""

    name: str


# Whom a GPU is rented for: a session or a named Bench job, never both, so ending one's GPUs never ends the other's.
type RentedFor = Session | BenchJob
SESSION = Session()


@dataclass(frozen=True)
class Ran:
    """How a command run on a GPU ended."""

    # The command's exit code: 0 when it succeeded.
    exit_code: int
    # What the command printed, its errors included, in the order printed; only the last megabyte when it printed more.
    output: str


class RunPod(Protocol):
    """RunPod, as Renting uses it. Every GPU it rents is on a Secure machine (ADR 49) and runs RunPod's template (ADR 35)."""

    async def cards(self) -> list[Card]:
        """Every Card RunPod offers now, with its price, in no particular order."""
        ...

    async def rent(self, card: Card, rented_for: RentedFor) -> str | None:
        """Starts one GPU on `card` for `rented_for`, a session or a Bench job, and returns the GPU's name, which no
        other GPU has had.

        Returns None when RunPod has no GPU of that Card free; nothing is then rented.
        """
        ...

    async def run(
        self, gpu: str, files: Mapping[str, bytes], command: str, secrets: Mapping[str, str], for_at_most: float
    ) -> Ran | None:
        """Runs `command` with bash on the GPU named `gpu`, in a new folder holding `files`, each at its relative path,
        and returns once the command has ended.

        Waits first for a GPU that was just rented to be up. Only this command sees `secrets`, as environment
        variables. Returns None once `for_at_most` seconds have passed since the call, waiting included, with the
        command not yet ended. Either way, and on cancelling, the command runs on until the GPU is ended.
        """
        ...

    async def rented(self) -> dict[str, RentedFor]:
        """The name of every GPU rented through this port and not yet ended, whichever run of the program rented it,
        each with whom it was rented for, in no particular order. The account's other GPUs, if any, are never listed."""
        ...

    async def runpod_log(self, gpu: str) -> str | None:
        """The Runpod log of the GPU named `gpu`, rented and not yet ended, as text: its System log and its Container
        log, as many of their last lines as RunPod gives and any that follow while they are read, one line each, in the
        order RunPod gives them, each starting with "System: " or "Container: " for its part. Read in about a second,
        and a few seconds at most.

        Returns None when RunPod gives no line of it in that time or can't give it, as its log is lost once the GPU is
        ended."""
        ...

    async def end(self, gpu: str) -> None:
        """Ends the GPU named `gpu`, so it is billed no more. Ending a GPU that has already ended succeeds."""
        ...

    async def spent(self, gpu: str) -> Decimal:
        """What RunPod has billed the account for the GPU named `gpu`, rented within the last day, in dollars, by its
        own billing: what it really cost, so far as RunPod has posted it."""
        ...

    async def charged_today(self) -> Decimal:
        """What RunPod has charged the account so far on its billing day, in dollars: for everything on the account,
        sessions' and Bench jobs' GPUs alike, so far as RunPod has posted it."""
        ...
