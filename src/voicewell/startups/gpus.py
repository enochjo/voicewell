"""scripts/gpus, on the Mac: plugs RunPod in with the key scripts/gpus read from the Keychain, and runs its
command."""

import asyncio
import os
import sys
from dataclasses import dataclass

from voicewell.front_desk.renting.runpod.adapter import RunPodAdapter
from voicewell.front_desk.renting.runpod.command import gpus_command
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.settings import read_settings


@dataclass(frozen=True)
class GpusSettings:
    """The key to the RunPod account."""

    runpod_api_key: str


def main() -> None:
    """Prints what scripts/gpus' subcommand, in the command's words, prints. Stops, naming it, when no RunPod key is
    saved."""
    key = read_settings(os.environ, GpusSettings).runpod_api_key
    print(asyncio.run(gpus_command(sys.argv[1:], RunPodAdapter(key), SystemClock())), end="")
