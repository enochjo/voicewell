"""The GPU half of a remake: what job.sh runs on a GPU the Bench rented (see CONTEXT.md)."""

import asyncio
import functools
import json
import logging
import os
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from voicewell.bench._shared.replay import AS_HEARD, HearingsShelf
from voicewell.bench._shared.replay.translating import ClipReading
from voicewell.bench._shared.settings import HomeShelfSettings, MacBenchFolder
from voicewell.bench._shared.test_clip_set.scenarios import SCENARIOS
from voicewell.bench._shared.test_clip_set import Recipe
from voicewell.bench._shared.test_clip_set.storage import TestClip, open_test_clip_set
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Listener, RecordedHearing, RecordingListener, heard_with
from voicewell.hearing.candidates import CANDIDATES, Candidate
from voicewell.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.hearing.timeline import hearing_times
from voicewell.home_shelf import HomeShelf
from voicewell.home_shelf.adapter import TigrisHomeShelf
from voicewell.renting import Card
from voicewell.settings import read_settings
from voicewell.startups import log_to_output

REMAKE_ORDER = "VOICEWELL_REMAKE_ORDER"


def main() -> None:
    """Hears the clips named by run.py's order, passed in this GPU's environment. Exits 1, saying why, when the GPU's
    hardware doesn't work (ADR 130), and with the traceback if anything else fails."""
    log_to_output(logging.INFO)
    home = read_settings(os.environ, HomeShelfSettings)
    # Loaded once, on the first clip: the order names one candidate.
    models = functools.cache(GpuModels)

    def listener_for(_clip: object, candidate: Candidate) -> GpuListener:
        # Each trip holds the played table's event loop, so the GPU hears each clip step for step as the Mac replays it.
        return GpuListener(models(candidate.speech_model), off_the_loop=False)

    shelf = TigrisHomeShelf(home.tigris_home_bucket, home.tigris_home_key_id, home.tigris_home_secret)
    record_hearings(os.environ, Path.cwd(), SCENARIOS, shelf, listener_for)


def record_hearings(
    environment: Mapping[str, str],
    folder: Path,
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    listener_for: Callable[[TestClip, Candidate], Listener],
) -> None:
    """Hears each clip the order in `environment`, the one the GPU was rented with, names, keeping its Recorded hearing
    as soon as it is heard. Tests stand in for a rented GPU by calling it with a fake RunPod's environment (ADR 150)."""
    asked = json.loads(environment[REMAKE_ORDER])
    candidate = CANDIDATES[asked["candidate"]]
    card = Card.read(asked)
    opened = open_test_clip_set(scenarios, asked["test_clip_set"], shelf, MacBenchFolder(str(folder)).local_copies())
    clips = list(opened.test_clips_named(asked["test_clips"]))
    hearings = HearingsShelf(shelf)
    with hearing_times(candidate.times_heard):
        while clips:
            # Let go of once kept: its Phones hold 11.5 MB of audio each for a 2-minute clip.
            clip = clips.pop(0)
            recording = RecordingListener(listener_for(clip, candidate))
            # Neither translating nor the Group's Remembered voices change anything Hearing asks.
            asyncio.run(clip.play(recording, ClipReading(AS_HEARD), GroupVoices.kept_in_memory()))
            hearings.keep(
                RecordedHearing(heard_with(recording.builds, candidate.times_heard), clip.audio, recording.kept()),
                card,
            )
