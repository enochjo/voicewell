"""Renting's RunPod port: the one way the app rents and ends GPUs (ADR 150). Its adapter and its fake sit beside it."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from voicewell.renting.card import Card


@dataclass(frozen=True)
class Session:
    """Whom a session's GPU is rented for: a session, any of them, as each runs on a GPU of its own (ADR 130)."""


@dataclass(frozen=True)
class BenchJob:
    """Whom a Bench job's GPU is rented for: the Bench job named `name`, a short name of letters, digits and dashes."""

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
# The variable of a start-up command's environment holding where its GPU deletes itself, as `queue_to_run` promises.
PODS_ADDRESS = "VOICEWELL_RUNPOD_PODS"


class LineStatus(StrEnum):
    """Where a request that waited in RunPod's line is in its life, by RunPod's names: still waiting, rented, failed
    (RunPod says why in its email), its wait run out, or cancelled."""

    QUEUED = "QUEUED"
    DEPLOYED = "DEPLOYED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class InLine:
    """A request that waited in RunPod's line: its name, its Card's, where it is in its life, and when its wait ends."""

    name: str
    card: str
    status: LineStatus
    expires_at: datetime


class Refused(Exception):
    """RunPod refused a request outright, for the reason it gave, which this exception says; nothing was rented."""


def rental_name(rented_for: RentedFor) -> str:
    """The name a GPU is rented with on RunPod, marking whom it is for."""
    match rented_for:
        case Session():
            return _SESSION_GPU_NAME
        case BenchJob(job):
            return f"{_BENCH_JOB_GPU_NAME}-{job}"


def is_a_sessions(name: str) -> bool:
    """Whether the GPU rented on RunPod with the name `name` is a session's, by the mark `rental_name` gives. A Bench
    job's GPU, named as any version of the app has named one, never is."""
    return name == _SESSION_GPU_NAME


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

    async def queue_to_run(
        self,
        card: Card,
        job: BenchJob,
        command: str,
        environment: Mapping[str, str],
        expires_at: datetime,
        notify_email: str,
        show: Callable[[Mapping[str, Any]], None],
    ) -> bool:
        """Asks for one GPU on `card` for the Bench job `job`, as `rent` does, that runs `command` with bash as it
        boots, with `environment` as its environment variables, so it starts its job with no further call. RunPod
        rents it at once when that Card has one free, and otherwise keeps the request in its own line, renting it as
        soon as one is, until `expires_at`, with the Mac off, and emails `notify_email`, an address on the RunPod
        account, when the GPU starts or the request fails or runs out of time. Calls `show` with the request exactly as
        sent, just before sending it, and returns whether the request waits in line, rather than renting at once.

        Beside `environment`, the command finds RUNPOD_POD_ID, the GPU's name; RUNPOD_API_KEY, a key for that GPU
        alone; and, as PODS_ADDRESS, the address beneath which, at its name, the GPU is asked about or deleted with
        that key. The command and its environment must fit in 100 KB, the most RunPod takes in a rental request
        (docs.runpod.io/api-reference-v2/pods/create-a-pod).

        Raises Refused, with RunPod's reason, when RunPod refuses the request outright; nothing is then asked for.
        """
        ...

    async def in_line(self, job: BenchJob) -> list[InLine]:
        """Every request `queue_to_run` left waiting in line for the Bench job `job`, whatever became of it, newest
        first."""
        ...

    async def cancel(self, request: str) -> None:
        """Takes the request named `request` out of RunPod's line, so it never rents; one no longer QUEUED is left as
        it is, and that succeeds."""
        ...

    async def rented_for_sessions(self) -> set[str]:
        """The name of every session's GPU rented through this port and not yet ended, whichever run of the program
        rented it. Bench jobs' GPUs and the account's other GPUs, if any, are never listed."""
        ...

    async def end(self, gpu: str) -> None:
        """Ends the GPU named `gpu`, so it is billed no more. Ending a GPU that has already ended succeeds."""
        ...
