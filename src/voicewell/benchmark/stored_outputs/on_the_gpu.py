import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from voicewell.benchmark.stored_outputs.on_shelf import hear
from voicewell.benchmark.test_set import MATERIAL, KeptTestSets
from voicewell.gpus import LONGEST_RUN
from voicewell.session.hearing import Listener
from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf.adapter import TigrisHomeShelf
from voicewell.shared.settings import log_to_output, read_settings

log = logging.getLogger(__name__)

_BENCHMARK_FOLDER = "benchmark/"


@dataclass(frozen=True)
class HearingOrder:
    hearing_language: str
    hearing_clips: str
    hearing_ends_by: datetime


@dataclass(frozen=True)
class HomeShelfSettings:
    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str


@dataclass(frozen=True)
class _OnTheGpuSettings:
    order: HearingOrder
    home: HomeShelfSettings


def benchmarks_shelf(settings: HomeShelfSettings) -> TigrisHomeShelf:
    return TigrisHomeShelf(
        settings.tigris_home_bucket,
        folder=_BENCHMARK_FOLDER,
        key_id=settings.tigris_home_key_id,
        secret=settings.tigris_home_secret,
    )


def main() -> None:
    from voicewell.session.hearing.listener.adapter import GpuListener, GpuModels
    from voicewell.shared.clock.adapter import SystemClock

    log_to_output(logging.INFO)
    settings = read_settings(os.environ, _OnTheGpuSettings)
    models, clock = GpuModels(), SystemClock()
    heard_on_the_gpu(
        settings.order,
        KeptTestSets(MATERIAL, benchmarks_shelf(settings.home), Path.cwd() / "test-sets"),
        lambda: GpuListener(models, clock, off_the_loop=False),
        clock=clock,
    )


def heard_on_the_gpu(
    order: HearingOrder, test_sets: KeptTestSets, listener: Callable[[], Listener], *, clock: Clock
) -> None:
    names = json.loads(order.hearing_clips)
    clips = {clip.name: clip for clip in test_sets.clips(order.hearing_language)}
    longest = timedelta(0)
    for done, name in enumerate(names):
        if clock.now() + longest > order.hearing_ends_by:
            log.warning(
                "Heard %d of %d Clips; stopping now, so this GPU ends before its %d-hour stop.",
                done,
                len(names),
                LONGEST_RUN // timedelta(hours=1),
            )
            return
        started = clock.now()
        hear(test_sets.shelf, clips[name], listener())
        longest = max(longest, clock.now() - started)
