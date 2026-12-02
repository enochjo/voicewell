"""The install trial's model check on a rented GPU: loads the GPU listener's three models as a session's GPU does,
hears silence once, and times the voiceprints of a busy beat.

Run on the GPU from the folder holding the app's code, with src on PYTHONPATH, a Python holding the GPU's group of
libraries, and HF_TOKEN set. It prints the Python and PyTorch it ran on, where that PyTorch came from, how long
downloading and loading took, and how long the GPU spends on a busy beat's voiceprints, then exits 0, or stops with
the failure's traceback.
"""

import asyncio
import logging
import statistics
import sys
import time

import torch

from voicewell.bench.app_log import log_to_output
from voicewell.hearing.listener import RATE, Window
from voicewell.hearing.listener.adapter import GpuListener, GpuModels

# A busy beat at today's 2 s spacing: 10 Phones, each giving a turn at every one of the Diarizer's 3 steps, each turn
# over 3 s of talking without a break, the most a 4 s window holds once the Diarizer has heard ahead.
PHONES = 10
TURNS_PER_PHONE = 3
TURN_SECONDS = 3.0


def main() -> None:
    # Its App log, such as the cores hearing is offered, goes to its output with the rest.
    log_to_output(logging.INFO)
    print(f"python {sys.version.split()[0]} at {sys.executable}")
    print(f"torch {torch.__version__} (CUDA {torch.version.cuda}) from {torch.__file__}")
    began = time.monotonic()
    models = GpuModels()
    print(f"all three models loaded in {time.monotonic() - began:.0f} s")

    silence = [
        Window(phone, torch.zeros(4 * RATE), 0.0, 4 * RATE, 0, 4 * RATE, transcribed=True)
        for phone in ("a Phone", "another Phone")
    ]
    trip = asyncio.run(GpuListener(models).hear(silence))
    print(f"heard 4 s of silence on 2 Phones: {len(trip.heard[0].guesses)} stretches of guesses, {trip.spent}")

    speech = torch.randn(PHONES * TURNS_PER_PHONE, round(TURN_SECONDS * RATE), device=models.device) * 0.1
    timings = []
    voiceprints: list[torch.Tensor] = []
    with torch.inference_mode():
        # The first run warms the GPU's kernels up and is told apart; the median of the other five is a beat's.
        for _ in range(6):
            torch.cuda.synchronize()
            started = time.perf_counter()
            voiceprints = [models.voiceprint(stretch) for stretch in speech]
            torch.cuda.synchronize()
            timings.append(time.perf_counter() - started)
    print(
        f"voiceprints of a busy beat, {PHONES} Phones by {TURNS_PER_PHONE} turns of {TURN_SECONDS} s, "
        f"{len(voiceprints[0])} numbers each: {statistics.median(timings[1:]) * 1000:.0f} ms on the GPU, "
        f"after a first {timings[0] * 1000:.0f} ms"
    )
    print(f"GPU memory in use: {torch.cuda.max_memory_allocated() / 2**30:.1f} GiB at most")


if __name__ == "__main__":
    main()
