"""The GPU half of the make-stored-model-outputs command: hearing the Clips its order names and keeping their Stored model outputs."""

import logging
from collections.abc import Callable, Mapping
from datetime import timedelta
from pathlib import Path

from voicewell.benchmark.making_stored_model_outputs.order import StoredModelOutputsOrder
from voicewell.benchmark.diarization import StoredModelOutputsOnShelf, Clip, kept_clips
from voicewell.clock import Clock
from voicewell.hearing import Listener
from voicewell.home_shelf import HomeShelf

log = logging.getLogger(__name__)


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
