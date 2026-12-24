"""What a GPU rented by the make-stored-model-outputs command runs, once its code is installed: it hears the Clips it was sent,
and keeps their Stored model outputs. All it is sent travels in its environment."""

import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from voicewell.benchmark.stored_outputs.on_shelf import hear
from voicewell.benchmark.test_set import MATERIAL, KeptTestSets
from voicewell.session.hearing import Listener
from voicewell.shared.clock import Clock
from voicewell.shared.settings import log_to_output, read_settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class HearingOrder:
    """What one GPU is to hear: Clips of the Test set of `hearing_language`, `hearing_clips` naming each, in order, as JSON; and
    when it must have ended by, so that it deletes itself before RunPod stops it."""

    hearing_language: str
    hearing_clips: str
    hearing_ends_by: datetime


@dataclass(frozen=True)
class HomeShelfSettings:
    """The Home shelf's keys, read on the Mac, which sends them to each GPU it rents to hear Clips."""

    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str


def main() -> None:
    """Hears the Clips this GPU was sent, with today's models, loaded once."""
    # Only here, on the GPU, so the Mac never loads the models' libraries.
    from voicewell.session.hearing.listener.adapter import GpuListener, GpuModels
    from voicewell.shared.clock.adapter import SystemClock
    from voicewell.shared.home_shelf.adapter import BENCHMARK_FOLDER, TigrisHomeShelf

    log_to_output(logging.INFO)
    order, home = read_settings(os.environ, HearingOrder, HomeShelfSettings)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, BENCHMARK_FOLDER, home.tigris_home_key_id, home.tigris_home_secret)
    models = GpuModels()
    # Each trip holds the played table's event loop, so the GPU hears each Clip step for step as the Mac replays it.
    heard_on_the_gpu(
        order,
        KeptTestSets(MATERIAL, shelf, Path.cwd() / "test-sets"),
        lambda: GpuListener(models, off_the_loop=False),
        SystemClock(),
    )


def heard_on_the_gpu(
    order: HearingOrder, test_sets: KeptTestSets, listener: Callable[[], Listener], clock: Clock
) -> None:
    """Hears each Clip of `order` in turn, each with a Listener of its own, keeping its Stored model outputs at once; and starts
    none that might, by `clock`, outlast the order's end, leaving it for the next run."""
    names = json.loads(order.hearing_clips)
    clips = {clip.name: clip for clip in test_sets.clips(order.hearing_language)}
    longest = timedelta(0)
    for done, name in enumerate(names):
        # The longest Clip heard so far is how long the next may take.
        if clock.now() + longest > order.hearing_ends_by:
            log.warning(
                "Heard %d of %d Clips; stopping now, so this GPU ends before its 2-hour stop.", done, len(names)
            )
            return
        started = clock.now()
        hear(test_sets.shelf, clips[name], listener())
        longest = max(longest, clock.now() - started)
