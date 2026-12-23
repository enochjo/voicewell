"""scripts/gpus, on the Mac: plugs RunPod in with the key scripts/gpus read from the Keychain, and runs its
command."""

import asyncio
import os
import sys

from voicewell.front_desk.renting.runpod.adapter import RunPodAdapter
from voicewell.front_desk.renting.runpod.command import gpus_command
from voicewell.shared.clock.adapter import SystemClock


def main() -> None:
    """Prints what scripts/gpus' subcommand, in the command's words, prints. Stops, naming it, when no RunPod key is
    saved."""
    if not (key := os.environ.get("RUNPOD_API_KEY")):
        sys.exit("No RunPod key is saved in the Mac's Keychain. Run scripts/set-up-accounts to save one.")
    print(asyncio.run(gpus_command(sys.argv[1:], RunPodAdapter(key), SystemClock())), end="")
