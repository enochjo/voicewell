"""Renting's RunPod port: the one way the app rents and ends GPUs (ADR 150). Its adapter and its fake sit beside it."""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from voicewell.renting.card import Card


@dataclass(frozen=True)
class Session:
    """Whom a session's GPU is rented for: a session, any of them, as each runs on a GPU of its own (ADR 130)."""


@dataclass(frozen=True)
class BenchJob:
    """Whom a Bench job's GPU is rented for: the Bench job named `name`, a short name of letters and digits."""

    name: str


# Whom a GPU is rented for: a session or a named Bench job, never both, so ending one's GPUs never ends the other's.
type RentedFor = Session | BenchJob
SESSION = Session()

# Whom a GPU is rented for is marked in the name it is rented with on RunPod, as every version of the app has marked it:
# the name every session's GPU is rented with, so the account's other GPUs, if any, are never taken for the app's; and
# the start of the name every Bench job's GPU is rented with, followed by its job's, so none is ever taken for a
# session's. The adapter and the fake both name and read names by this one rule.
_SESSION_GPU_NAME = "voicewell"
_BENCH_JOB_GPU_NAME = "voicewell-bench"


def rental_name(rented_for: RentedFor) -> str:
    """The name a GPU is rented with on RunPod, marking whom it is for."""
    match rented_for:
        case Session():
            return _SESSION_GPU_NAME
        case BenchJob(job):
            return f"{_BENCH_JOB_GPU_NAME}-{job}"


def rented_for_by_name(name: str) -> RentedFor | None:
    """Whom the GPU rented on RunPod with the name `name` is for, by the mark `rental_name` gives, or None when it isn't
    the app's.

    Every name the app has ever rented with is still read, so no GPU of an earlier version is left running unseen.
    """
    if name == _SESSION_GPU_NAME:
        return SESSION
    # A GPU named without a job, by a Bench run before jobs were named, belongs to a job no run holds.
    if name.startswith(_BENCH_JOB_GPU_NAME):
        return BenchJob(name.removeprefix(_BENCH_JOB_GPU_NAME).removeprefix("-"))
    return None


@dataclass(frozen=True)
class Ran:
    """How a command run on a GPU ended."""

    # The command's exit code: 0 when it succeeded.
    exit_code: int
    # What the command printed, its errors included, in the order printed; only the last megabyte when it printed more.
    output: str


class RunPod(Protocol):
    """RunPod, as Renting uses it. Every GPU it rents is on a Secure machine (ADR 132) and runs RunPod's template (ADR 130)."""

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
