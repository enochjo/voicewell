"""What a GPU the make-stored-model-outputs command rented does: the order it is sent, saying the Clips it is to hear
and the Home shelf's keys it keeps their Stored model outputs with, as each travels in its environment; and, once its
code is installed, hearing those Clips and keeping their Stored model outputs."""

import json
import logging
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from voicewell.benchmark.clips import Clip, kept_clips
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.candidates import TODAY
from voicewell.clock import Clock
from voicewell.hearing import Listener
from voicewell.home_shelf import HomeShelf
from voicewell.renting import Card
from voicewell.settings import read_settings
from voicewell.startups import log_to_output

log = logging.getLogger(__name__)

_ORDER = "VOICEWELL_HEARING_ORDER"


@dataclass(frozen=True)
class StoredModelOutputsOrder:
    """The Clips one GPU hears, each by its set's fingerprint and its name, in order, on the Card it was rented
    on, and when it must have ended by, so it deletes itself before RunPod's 2-hour stop leaves it stopped."""

    clips: tuple[tuple[str, str], ...]
    card: Card
    ends_by: datetime

    def environment(self) -> dict[str, str]:
        asked = {
            "clips": [list(clip) for clip in self.clips],
            "ends_by": self.ends_by.isoformat(),
            **self.card.written(),
        }
        return {_ORDER: json.dumps(asked)}

    @staticmethod
    def read(environment: Mapping[str, str]) -> "StoredModelOutputsOrder":
        """The order `environment` carries, whatever else it holds."""
        asked = json.loads(environment[_ORDER])
        return StoredModelOutputsOrder(
            tuple((test_set, name) for test_set, name in asked["clips"]),
            Card.read(asked),
            datetime.fromisoformat(asked["ends_by"]),
        )


@dataclass(frozen=True)
class HomeShelfSettings:
    """The Home shelf's keys, read on the Mac and on a GPU the make-stored-model-outputs command rents, which the Mac sends them."""

    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str


def main() -> None:
    """Hears the Clips the order in this GPU's environment names, with today's models, loaded once."""
    # The adapters are loaded only here, on the GPU, so the Mac never loads the models' libraries.
    from voicewell.clock.adapter import SystemClock
    from voicewell.hearing.listener.adapter import GpuListener, GpuModels
    from voicewell.home_shelf.adapter import BENCHMARK_FOLDER, TigrisHomeShelf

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


def heard_on_the_gpu(
    environment: Mapping[str, str],
    local_copies: Path,
    shelf: HomeShelf,
    listener_for: Callable[[Clip], Listener],
    clock: Clock,
) -> None:
    """Hears each Clip the order names, in turn, each with its own Listener, keeping each one's Stored model outputs on
    `shelf` at once, and starts no clip that might, by `clock`, outlast the order's end, leaving it for the next run."""
    order = StoredModelOutputsOrder.read(environment)
    longest = timedelta(0)
    # Each Clip's Stored model outputs are kept under the builds its Listener says it heard with, so none are given here.
    stored_outputs = StoredModelOutputsOnShelf(shelf, ())
    sets: dict[str, dict[str, Clip]] = {}
    for done, (test_set, name) in enumerate(order.clips):
        # The longest clip heard so far is how long the next may take.
        if clock.now() + longest > order.ends_by:
            log.warning(
                "Heard %d of %d clips; stopping now, so this GPU ends before its 2-hour stop.", done, len(order.clips)
            )
            return
        started = clock.now()
        if test_set not in sets:
            sets[test_set] = {clip.name: clip for clip in kept_clips(test_set, shelf, local_copies)}
        clip = sets[test_set][name]
        stored_outputs.hear(clip, listener_for(clip), order.card)
        longest = max(longest, clock.now() - started)
