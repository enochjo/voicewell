"""The GPU half of a remake: what job.sh runs on a GPU the Bench rented."""

import asyncio
import functools
import json
import logging
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.hearings.hearings_shelf import HearingsShelf
from voicewell.bench.hearings.translating import AS_HEARD, ReadingOneClip
from voicewell.bench.from_settings import home_shelf
from voicewell.bench.clip_set import Recipe
from voicewell.bench.clip_set import TestClip, open_test_clip_set, recipes_of
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Listener, RecordedHearing, RecordingListener, heard_with
from voicewell.hearing.candidates import CANDIDATES, Candidate
from voicewell.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.hearing.timeline import hearing_times
from voicewell.home_shelf import HomeShelf
from voicewell.renting import Card
from voicewell.startups import log_to_output

_REMAKE_ORDER = "VOICEWELL_REMAKE_ORDER"


@dataclass(frozen=True)
class RemakeOrder:
    """What one rented GPU is to remake: the Test clips named, of one Test clip set, heard as one candidate build, on
    the Card it was rented on. Sent in the GPU's environment, as `environment` gives it, and read there by `read`."""

    test_clip_set: str
    candidate: Candidate
    test_clips: tuple[str, ...]
    card: Card

    def environment(self) -> dict[str, str]:
        """The order as the GPU's environment carries it."""
        written = {
            "test_clip_set": self.test_clip_set,
            "candidate": self.candidate.name,
            "test_clips": [*self.test_clips],
        }
        return {_REMAKE_ORDER: json.dumps({**written, **self.card.written()})}

    @staticmethod
    def read(environment: Mapping[str, str]) -> "RemakeOrder":
        """The order `environment` carries, as `environment` wrote it, whatever else the environment holds."""
        asked = json.loads(environment[_REMAKE_ORDER])
        return RemakeOrder(
            asked["test_clip_set"], CANDIDATES[asked["candidate"]], tuple(asked["test_clips"]), Card.read(asked)
        )


def main() -> None:
    """Hears the clips named by run.py's order, passed in this GPU's environment. Exits 1, saying why, when the GPU's
    hardware doesn't work (ADR 130), and with the traceback if anything else fails."""
    log_to_output(logging.INFO)
    shelf = home_shelf(os.environ)
    # Loaded once, on the first clip: the order names one candidate.
    models = functools.cache(GpuModels)

    def listener_for(_clip: object, candidate: Candidate) -> GpuListener:
        # Each trip holds the played table's event loop, so the GPU hears each clip step for step as the Mac replays it.
        return GpuListener(models(candidate.speech_model), off_the_loop=False)

    record_hearings(os.environ, Path.cwd(), recipes_of(RemakeOrder.read(os.environ).test_clip_set), shelf, listener_for)


def record_hearings(
    environment: Mapping[str, str],
    local_copies: Path,
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    listener_for: Callable[[TestClip, Candidate], Listener],
) -> None:
    """Hears each clip the order in `environment`, the one the GPU was rented with, names, keeping its Recorded hearing
    as soon as it is heard, copying its Test clips into `local_copies`. Tests stand in for a rented GPU by calling it
    with a fake RunPod's environment (ADR 150)."""
    order = RemakeOrder.read(environment)
    candidate = order.candidate
    opened = open_test_clip_set(scenarios, order.test_clip_set, shelf, local_copies)
    clips = list(opened.test_clips_named(order.test_clips))
    hearings = HearingsShelf(shelf)
    with hearing_times(candidate.times_heard):
        while clips:
            # Let go of once kept: its Phones hold 11.5 MB of audio each for a 2-minute clip.
            clip = clips.pop(0)
            recording = RecordingListener(listener_for(clip, candidate))
            # Neither translating nor the Group's Remembered voices change anything Hearing asks.
            asyncio.run(clip.play(recording, ReadingOneClip(AS_HEARD), GroupVoices.kept_in_memory()))
            hearings.keep(
                RecordedHearing(heard_with(recording.builds, candidate.times_heard), clip.audio, recording.kept()),
                order.card,
            )
