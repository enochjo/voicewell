import argparse
import asyncio
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from voicewell.gpus import SESSIONS, GpuState, RentedGpu
from voicewell.gpus.runpod import NoLog, Refused, RunPod, RunPodFailed
from voicewell.gpus.runpod.adapter import runpod_with_the_clouds_key
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.settings import read_command


@dataclass(frozen=True)
class _Words:
    subcommand: Literal["list", "log", "end"]
    name: str | None


def main() -> None:
    print(asyncio.run(gpus_command(sys.argv[1:], runpod_with_the_clouds_key(), SystemClock())), end="")


async def gpus_command(arguments: Sequence[str], runpod: RunPod, clock: Clock) -> str:
    parser = argparse.ArgumentParser(prog="scripts/gpus", description="The GPUs rented on the RunPod account.")
    subcommands = parser.add_subparsers(dest="subcommand", required=True)
    subcommands.add_parser("list", help="every GPU rented on the account")
    log = subcommands.add_parser("log", help="one GPU's live RunPod log, its System log and its Container log")
    log.add_argument("name", help="the GPU's name, as list shows it")
    end = subcommands.add_parser("end", help="end a GPU, so it is billed no more; never a live session's")
    end.add_argument("name", help="the GPU's name, as list shows it; every GPU of that name is ended")
    said = parser.parse_args(arguments)
    try:
        return await _answered(read_command(parser, said, _Words), runpod, clock)
    except Refused as refused:
        sys.exit(f"RunPod refused the ask ({refused}). It needs a RunPod key that allows All.")
    except RunPodFailed as failed:
        sys.exit(f"RunPod didn't answer, so try again in a while ({failed}).")


async def _answered(words: _Words, runpod: RunPod, clock: Clock) -> str:
    rented = await runpod.rented()
    if words.subcommand == "list":
        return _listed(rented, clock.now())
    named = [gpu for gpu in rented if gpu.name == words.name]
    if not named:
        return f"No GPU named {words.name} is rented now.\n"
    if words.subcommand == "log":
        logs = [(gpu.name, await runpod.log(gpu.gpu)) for gpu in named]
        return "".join(f"RunPod gave no log of {name}.\n" if isinstance(log, NoLog) else log for name, log in logs)
    return await _ended(named, runpod)


def _listed(rented: Sequence[RentedGpu], now: datetime) -> str:
    if not rented:
        return "Nothing is rented on the RunPod account.\n"
    lines = []
    for gpu in sorted(rented, key=lambda gpu: gpu.rented_at):
        minutes = int((now - gpu.rented_at).total_seconds()) // 60
        lines.append(
            f"{gpu.name}: {gpu.state}, on an {gpu.card} at ${gpu.dollars_per_hour:.2f} an hour, "
            f"for {minutes // 60} h {minutes % 60:02d} min.\n"
        )
    return "".join(lines)


async def _ended(named: Sequence[RentedGpu], runpod: RunPod) -> str:
    name = named[0].name
    if name.startswith(SESSIONS) and any(gpu.state is not GpuState.STOPPED for gpu in named):
        sys.exit(
            f"{name} is a session's GPU, so it is left running. Only the Front desk ends a session's GPU, because "
            "ending a session also means its Receipt and the Host's Credits."
        )
    for gpu in named:
        await runpod.end(gpu.gpu)
    return f"{name} is ended, and billed no more.\n"
