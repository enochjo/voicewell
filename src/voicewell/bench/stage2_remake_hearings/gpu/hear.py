"""The GPU half of a remake: what work.sh runs on a GPU the Bench rented, and its stand-in for tests (see CONTEXT.md)."""

import asyncio
import json
import logging
import os
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from voicewell.bench._shared.replay.hearings_shelf import HearingsShelf
from voicewell.bench._shared.replay.translating import AS_HEARD, ClipReading
from voicewell.bench._shared.settings import HomeShelfSettings, MacBenchFolder
from voicewell.bench._shared.test_clip_set.scenarios import SCENARIOS
from voicewell.bench._shared.test_clip_set.storage import Recipe, TestClip, open_test_clip_set
from voicewell.bench.stage2_remake_hearings import job
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Listener, RecordedHearing, RecordingListener, heard_with
from voicewell.hearing.candidates import CANDIDATES, Candidate
from voicewell.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.hearing.timeline import hearing_times
from voicewell.home_shelf import HomeShelf
from voicewell.home_shelf.adapter import TigrisHomeShelf
from voicewell.renting import BenchJob, Card, LineStatus, RunPod
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import read_settings
from voicewell.startups import log_to_output

REMAKE_ORDER = "VOICEWELL_REMAKE_ORDER"

log = logging.getLogger(__name__)


def main() -> None:
    """A remake's work on a GPU the Bench rented, run by work.sh. Exits 1, saying why, when the GPU has no working GPU
    (ADR 130), and with the traceback if anything else fails."""
    log_to_output(logging.INFO)
    home = read_settings(os.environ, HomeShelfSettings)
    # One speech model's models at a time, so even the 7B's fit.
    loaded: dict[str, GpuModels] = {}

    def listener_for(_clip: object, candidate: Candidate) -> GpuListener:
        if candidate.speech_model not in loaded:
            loaded.clear()
            loaded[candidate.speech_model] = GpuModels(candidate.speech_model)
        # Each trip holds the played table's event loop, so the GPU hears each clip step for step as the Mac replays it.
        return GpuListener(loaded[candidate.speech_model], off_the_loop=False)

    # The key RunPod gives this GPU alone, which also cancels this job's other requests still waiting in line.
    runpod = RunPodAdapter(os.environ["RUNPOD_API_KEY"])
    shelf = TigrisHomeShelf(home.tigris_home_bucket, home.tigris_home_key_id, home.tigris_home_secret)
    hear_on_this_gpu(os.environ[REMAKE_ORDER], Path.cwd(), SCENARIOS, shelf, listener_for, runpod)


def hear_on_this_gpu(
    order: str,
    folder: Path,
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    listener_for: Callable[[TestClip, Candidate], Listener],
    runpod: RunPod,
) -> None:
    """First cancels this job's requests still waiting in RunPod's line, so normally only this GPU runs, then keeps
    each clip's Recorded hearing as soon as it is heard. A cancel RunPod fails is logged and the hearing goes on."""
    try:
        asyncio.run(_cancel_the_others(runpod))
    # A second GPU costs at most its own time limit; stopping here would lose every hearing this GPU was rented for.
    except Exception:
        log.exception("Cancelling this job's other requests in RunPod's line failed; hearing anyway")
    asked = json.loads(order)
    opened = open_test_clip_set(scenarios, asked["test_clip_set"], shelf, MacBenchFolder(str(folder)).local_copies())
    card = Card.read(asked)
    hearings = HearingsShelf(shelf)
    for heard_as in asked["candidates"]:
        candidate = CANDIDATES[heard_as["candidate"]]
        clips = list(opened.test_clips_named(heard_as["test_clips"]))
        with hearing_times(candidate.times_heard):
            while clips:
                # Let go of once kept: its Phones hold 11.5 MB of audio each for a 2-minute clip.
                clip = clips.pop(0)
                recording = RecordingListener(listener_for(clip, candidate))
                # Neither translating nor the Group's Remembered voices change anything Hearing asks.
                asyncio.run(clip.play(recording, ClipReading(AS_HEARD), GroupVoices.kept_in_memory()))
                hearings.keep(
                    RecordedHearing(
                        heard_with(recording.builds, candidate.times_heard),
                        clip.audio,
                        recording.kept(),
                    ),
                    card,
                )


async def _cancel_the_others(runpod: RunPod) -> None:
    # shortcut: a Card freed before this runs, minutes after boot, starts a second GPU, capped by its own TIME (#573).
    for request in await runpod.in_line(BenchJob(job.NAME)):
        if request.status == LineStatus.QUEUED:
            await runpod.cancel(request.name)


def on_a_rented_gpu(
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    listener_for: Callable[[TestClip, Candidate], Listener],
    runpod: RunPod,
) -> Callable[[Mapping[str, str]], None]:
    """A remake's GPU stood in for in this process (ADR 150), given the environment it was rented with, reaching
    `runpod` as it would with its own key."""

    def boot(environment: Mapping[str, str]) -> None:
        with tempfile.TemporaryDirectory() as folder:
            hear_on_this_gpu(environment[REMAKE_ORDER], Path(folder), scenarios, shelf, listener_for, runpod)

    return boot
