"""scripts/gpus, on the Mac: lists, reads the log of and ends the GPUs rented on the RunPod account."""

import argparse
import asyncio
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from voicewell.gpus import SESSIONS, GpuState, RentedGpu
from voicewell.gpus.runpod import Refused, RunPod, RunPodFailed
from voicewell.gpus.runpod.adapter import RunPodAdapter
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.settings import read_settings


@dataclass(frozen=True)
class GpusSettings:
    """The key to the RunPod account."""

    runpod_api_key: str


def main() -> None:
    """Prints what scripts/gpus does with the words it was given. scripts/gpus reads the key from the Keychain."""
    key = read_settings(os.environ, GpusSettings).runpod_api_key
    print(asyncio.run(gpus_command(sys.argv[1:], RunPodAdapter(key), SystemClock())), end="")


async def gpus_command(arguments: Sequence[str], runpod: RunPod, clock: Clock) -> str:
    """What scripts/gpus prints, given its words after the command's name. Stops, saying why, when RunPod doesn't do as
    asked."""
    parser = argparse.ArgumentParser(prog="scripts/gpus", description="The GPUs rented on the RunPod account.")
    subcommands = parser.add_subparsers(dest="subcommand", required=True)
    subcommands.add_parser("list", help="every GPU rented on the account")
    log = subcommands.add_parser("log", help="one GPU's live Runpod log, its System log and its Container log")
    log.add_argument("name", help="the GPU's name, as list shows it")
    end = subcommands.add_parser("end", help="end a GPU, so it is billed no more; never a live session's")
    end.add_argument("name", help="the GPU's name, as list shows it; every GPU of that name is ended")
    words = parser.parse_args(arguments)
    try:
        rented = await runpod.rented()
        if words.subcommand == "list":
            return _listed(rented, clock.now())
        named = [gpu for gpu in rented if gpu.name == words.name]
        if not named:
            return f"No GPU named {words.name} is rented now.\n"
        if words.subcommand == "log":
            return "".join([await runpod.log(gpu.gpu) or f"RunPod gave no log of {gpu.name}.\n" for gpu in named])
        return await _ended(named, runpod)
    except Refused as refused:
        sys.exit(
            f"RunPod refused the RunPod key saved in the Mac's Keychain ({refused}). "
            "Run scripts/accounts set-up to save a working one."
        )
    except RunPodFailed as failed:
        sys.exit(f"RunPod didn't answer, so try again in a while ({failed}).")


def _listed(rented: list[RentedGpu], now: datetime) -> str:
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


async def _ended(named: list[RentedGpu], runpod: RunPod) -> str:
    name = named[0].name
    # Deliberately no override: ending a live session also means its Ending and the Host's Credits. A stopped one,
    # such as one RunPod's scheduled stop stopped, is no longer live.
    if name.startswith(SESSIONS) and any(gpu.state is not GpuState.STOPPED for gpu in named):
        sys.exit(
            f"{name} is a session's GPU, so it is left running. Only the Front desk ends a session's GPU, because "
            "ending a session also means its Ending and the Host's Credits."
        )
    for gpu in named:
        await runpod.end(gpu.gpu)
    return f"{name} is ended, and billed no more.\n"
