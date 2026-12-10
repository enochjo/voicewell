"""Renting's RunPod port: the one way the app rents and ends GPUs (ADR 150). Its adapter and its fake sit beside it."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from voicewell.renting.card import Card

__all__ = ["SESSION", "BenchJob", "GpuState", "NotVoicewells", "Refused", "RentedGpu", "RunPod", "Session"]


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


@dataclass(frozen=True)
class NotVoicewells:
    """Whom a GPU rented on the account outside the app is for: nothing of Voicewell's, such as one the owner rented on
    RunPod's website."""


NOT_VOICEWELLS = NotVoicewells()

# Whom a GPU is rented for is marked in the name it is rented with on RunPod, as every version of the app has marked it:
# the name every session's GPU is rented with, so the account's other GPUs, if any, are never taken for the app's; and
# the start of the name every Bench job's GPU is rented with, followed by its job's, so none is ever taken for a
# session's. Before Bench jobs had names, a Bench run's GPU was rented with that start alone. The adapter and the fake
# both name and read names by this one rule.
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
    """Whom the GPU rented on RunPod with the name `name` is for, by the mark `rental_name` gives, as any version of
    the app has given it. A Bench run's GPU named before Bench jobs had names is the Bench job with the empty name."""
    if name == _SESSION_GPU_NAME:
        return SESSION
    # The plain name is a Bench run's from before Bench jobs had names; #659 found one still billing on the account.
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
    """One GPU rented on the account and not yet ended: its name, whom it is for, its state, the Card it is on, with
    what it costs an hour, and when it was rented."""

    gpu: str
    rented_for: RentedFor | NotVoicewells
    state: GpuState
    card: Card
    rented_at: datetime


class RunPod(Protocol):
    """RunPod, as Renting uses it. Every GPU it rents is on a Secure machine (ADR 132) and runs RunPod's template (ADR 130)."""

    async def cards(self) -> list[Card]:
        """Every Card RunPod offers now, with its price, in no particular order."""
        ...

    async def rent(self, card: Card, rented_for: RentedFor, stop_at: datetime) -> str | None:
        """Starts one GPU on `card` for `rented_for`, a session or a Bench job, and returns the GPU's name, which no
        other GPU has had. RunPod itself stops the GPU at `stop_at`, a time to come, usually within about 90 seconds
        of it, whatever the app is doing; stopped, it runs and bills no more compute, and is listed as stopped until
        it is ended.

        Returns None when RunPod has no GPU of that Card free; nothing is then rented.
        """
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
        """Starts one GPU on `card` for the Bench job `job`, stopped at `stop_at` as `rent` says, that runs `command`
        with bash as it boots, with `environment` as its environment variables, so it starts its job with no further
        call, and returns the GPU's name. Calls `show` with the request exactly as sent, just before sending it.

        RunPod deletes the GPU as soon as the command ends, however it ends, finished, failed or told to stop, and
        never runs it again; stopped at `stop_at` before then, the GPU is stopped, not deleted, as `rent` says.

        Beside `environment`, the command finds RUNPOD_POD_ID, the GPU's name. The command and its environment must
        fit in 100 KB, the most RunPod takes in a rental request (docs.runpod.io/api-reference-v2/pods/create-a-pod).

        Returns None when RunPod has no GPU of that Card free; nothing is then rented. Raises Refused, with RunPod's
        reason, when RunPod refuses the request outright; nothing is then rented.
        """
        ...

    async def rented(self) -> list[RentedGpu]:
        """Every GPU rented on the account and not yet ended, stopped ones too, whoever rented it and whichever run of the program, in
        no particular order. Whom each is for is read from its name on RunPod, by `rented_for`.

        Raises Refused, with RunPod's reason, when RunPod refuses the account's key."""
        ...

    async def log(self, gpu: str) -> str | None:
        """The Runpod log of the GPU named `gpu`, rented and not yet ended, as text: its System log and its Container
        log, as many of their last lines as RunPod gives and any that follow while they are read, one line each, in the
        order RunPod gives them, each starting with "System: " or "Container: " for its part. Read in about a second,
        and a few seconds at most.

        Returns None when RunPod gives no line of it in that time or can't give it, as for a GPU that has ended or
        was never rented. Raises Refused, with RunPod's reason, when RunPod refuses the account's key."""
        ...

    async def end(self, gpu: str) -> None:
        """Ends the GPU named `gpu`, so it is billed no more. Ending a GPU that has already ended succeeds."""
        ...
