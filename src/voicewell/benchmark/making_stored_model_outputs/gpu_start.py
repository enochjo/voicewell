"""What a GPU the make-stored-model-outputs command rented runs, once its code is installed: it hears the Clips its order names."""

import logging
import os
from pathlib import Path

from voicewell.benchmark.making_stored_model_outputs import heard_on_the_gpu
from voicewell.benchmark.making_stored_model_outputs.order import HomeShelfSettings
from voicewell.candidates import TODAY
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.home_shelf.adapter import BENCHMARK_FOLDER, TigrisHomeShelf
from voicewell.settings import read_settings
from voicewell.startups import log_to_output


def main() -> None:
    """Hears the Clips the order in this GPU's environment names, with today's models, loaded once."""
    log_to_output(logging.INFO)
    shelf = read_settings(os.environ, HomeShelfSettings)
    models = GpuModels(TODAY.speech_model)
    heard_on_the_gpu(
        os.environ,
        Path.cwd(),
        TigrisHomeShelf(shelf.tigris_home_bucket, BENCHMARK_FOLDER, shelf.tigris_home_key_id, shelf.tigris_home_secret),
        # Each trip holds the played table's event loop, so the GPU hears each clip step for step as the Mac replays it.
        lambda _clip: GpuListener(models, off_the_loop=False),
        SystemClock(),
    )
