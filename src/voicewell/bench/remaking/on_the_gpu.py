"""The GPU half of the remaking command: hearing the Test clips its order names and keeping each Recorded hearing."""

import logging
from collections.abc import Callable, Mapping
from datetime import timedelta
from pathlib import Path

from voicewell.bench.remaking.order import HearingOrder
from voicewell.bench.hearing import RecordedHearings, TestClip, kept_test_clips
from voicewell.clock import Clock
from voicewell.hearing import Listener
from voicewell.home_shelf import HomeShelf

log = logging.getLogger(__name__)


def heard_on_the_gpu(
    environment: Mapping[str, str],
    local_copies: Path,
    shelf: HomeShelf,
    listener_for: Callable[[TestClip], Listener],
    clock: Clock,
) -> None:
    """Hears each Test clip the order names, in turn, each with its own Listener, keeping each Recorded hearing on
    `shelf` at once, and starts no clip that might, by `clock`, outlast the order's end, leaving it for the next run."""
    order = HearingOrder.read(environment)
    longest = timedelta(0)
    # Hearing keeps each hearing under the builds its Listener says it heard with, so none are given here.
    hearings = RecordedHearings(shelf, ())
    sets: dict[str, dict[str, TestClip]] = {}
    for done, (test_clip_set, name) in enumerate(order.clips):
        # The longest clip heard so far is how long the next may take.
        if clock.now() + longest > order.ends_by:
            log.warning(
                "Heard %d of %d clips; stopping now, so this GPU ends before its 2-hour stop.", done, len(order.clips)
            )
            return
        started = clock.now()
        if test_clip_set not in sets:
            sets[test_clip_set] = {clip.name: clip for clip in kept_test_clips(test_clip_set, shelf, local_copies)}
        clip = sets[test_clip_set][name]
        hearings.hear(clip, listener_for(clip), order.card)
        longest = max(longest, clock.now() - started)
