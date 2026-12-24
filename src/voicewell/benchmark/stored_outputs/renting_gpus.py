"""The Mac half of the make-stored-model-outputs command: choosing the Clips to hear, splitting them across GPUs so each ends
before RunPod stops it, and renting those GPUs with this checkout's code, never two for one Clip."""

import asyncio
import json
import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from voicewell.benchmark.mac import Mac, Stopped
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.benchmark.stored_outputs.on_the_gpu import HearingOrder
from voicewell.benchmark.test_set import KeptTestSets
from voicewell.gpus import (
    LEFT_OUT_FOR,
    LONGEST_RUN,
    AnswerLost,
    GpuJob,
    Gpus,
    GpuState,
    NoGpu,
    RentedGpu,
    RunPodFailed,
    packed_code,
)
from voicewell.session.config import Config
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import SESSION_MEMORY_GB
from voicewell.shared.settings import as_environment

log = logging.getLogger(__name__)

_START_SCRIPT = (Path(__file__).parent / "job.sh").read_text()
_CODE = "code.tar.gz"
# Where each rental keeps its code and logs on the Home shelf, in a folder claimed in the Mac's Benchmark folder.
_RENTALS = "model-outputs-rentals"
# What the name of every GPU rented here, and of no other, begins with.
_OURS = "voicewell-benchmark-"
# How long until RunPod is asked again whether it lists a GPU just rented. Guessed.
_ASKED_AGAIN_AFTER = timedelta(seconds=10)

# Measured: the first round of 14 Dec heard about 62 Clips on an RTX A4000 in the 7,000 s between installing and
# being stopped.
_EACH_CLIP = timedelta(seconds=112)
# Guessed: a quarter more for a slower Card, and 15 minutes to rent, start, install and load the models, over twice
# the slowest start measured.
_EACH_CLIP_AT_WORST = _EACH_CLIP * 1.25
_START = timedelta(minutes=15)
_CLIPS_PER_GPU = (LONGEST_RUN - _START) // _EACH_CLIP_AT_WORST
# A GPU ends this long before RunPod would stop it, to keep its log and exit, so RunPod deletes it: one RunPod stops
# bills on for its disk until ended by hand. RunPod stops it usually within 90 s of when it was asked to.
_ENDING = timedelta(minutes=5)


@dataclass(frozen=True)
class _HearingSettings:
    """What a GPU's start script reads: the rental's folder on the Home shelf, by its address, and its own log's name there; and
    when hearing must have ended, in seconds since 1970."""

    rental_folder: str
    rental_log: str
    hearing_stopped_at: str


def hear_on_gpus(
    mac: Mac, test_sets: KeptTestSets, language: str, shipped: Config, gpus: Gpus, secrets: Mapping[str, str]
) -> str:
    """Rents GPUs to hear every Clip of the Test set of `language` that doesn't replay yet by the `shipped` Config, `secrets`
    going to them alone, and says what was rented, or is hearing already. Raises Stopped when one it needs can't be."""
    clips = test_sets.clips(language)
    # Held until all are rented, so a second command beside this one finds them.
    with mac.turn("scripts/bench make-stored-model-outputs"):
        # Before what replays is looked for: a GPU gone by now has kept all it heard.
        if hearing := asyncio.run(_hearing(gpus)):
            return _under_way(hearing, mac.clock)
        replaying = StoredModelOutputsOnShelf(mac).replaying(clips, shipped)
        to_hear = [clip.name for clip in clips if clip.name not in replaying]
        if not to_hear:
            return "Every Clip already has Stored model outputs that replay, so no GPU was rented."
        return _rented_for(to_hear, language, mac, gpus, secrets)


def _rented_for(to_hear: Sequence[str], language: str, mac: Mac, gpus: Gpus, secrets: Mapping[str, str]) -> str:
    """Rents GPUs to hear the Clips `to_hear`, and says what was rented. Raises Stopped, saying the same, when one can't be."""
    rental = mac.new_folder(mac.benchmark_folder / _RENTALS, f"{mac.clock.now():%Y-%m-%d-%H%M%S}").name
    folder = f"{_RENTALS}/{rental}/"
    mac.shelf.put(f"{folder}{_CODE}", packed_code())
    rented: list[tuple[RentedGpu, int]] = []
    for number, share in enumerate(_shares(to_hear), start=1):
        ends_by = mac.clock.now() + LONGEST_RUN - _ENDING
        order = HearingOrder(language, json.dumps(share), ends_by)
        settings = _HearingSettings(
            mac.shelf.address(folder), f"gpu-{number}.log", str(math.floor(ends_by.timestamp()))
        )
        environment = {**secrets, **as_environment(order), **as_environment(settings)}
        name = f"{_OURS}{rental}-{number}"
        match asyncio.run(_rented(gpus, mac.clock, name, environment)):
            case RentedGpu() as gpu:
                rented.append((gpu, len(share)))
            case NoGpu(why):
                raise Stopped(" ".join([why, *([_said(rented, folder)] if rented else [])]))
            case AnswerLost():
                raise Stopped(
                    f"RunPod didn't say whether it rented {name}, nor has it listed it since, so no more were rented. "
                    f"Run this again in a while: it rents none while one is still hearing. {_said(rented, folder) if rented else ''}".strip()
                )
    return _said(rented, folder)


async def _hearing(gpus: Gpus) -> list[RentedGpu]:
    """The GPUs rented here before that still run. Raises Stopped when RunPod doesn't say."""
    try:
        listed = await gpus.rented()
    except RunPodFailed as failed:
        raise Stopped(
            f"RunPod didn't say which GPUs are hearing Clips already, so none was rented: try again in a while ({failed})."
        ) from failed
    # A stopped one hears no more, so its Clips are free to be heard again.
    return [gpu for gpu in listed if gpu.name.startswith(_OURS) and gpu.state is not GpuState.STOPPED]


def _under_way(hearing: Sequence[RentedGpu], clock: Clock) -> str:
    each = [
        f"{gpu.name}, an {gpu.card} at ${gpu.dollars_per_hour:.2f} an hour, rented "
        f"{(clock.now() - gpu.rented_at) // timedelta(minutes=1)} minutes ago"
        for gpu in hearing
    ]
    return (
        f"Clips are being heard already, so no GPU was rented. Still hearing: {'; '.join(each)}. Each deletes itself once "
        "done, or just before its 2-hour stop; run this again then, for any Clip left."
    )


async def _rented(
    gpus: Gpus, clock: Clock, name: str, environment: Mapping[str, str]
) -> RentedGpu | NoGpu | AnswerLost:
    """Rents the GPU `name`, and returns only once RunPod lists it, or has had time to, so the next command finds it."""
    job = GpuJob(name, SESSION_MEMORY_GB, _START_SCRIPT, lambda _card: environment)
    answer = await gpus.rent(job, lambda _card: None)
    if isinstance(answer, NoGpu):
        return answer
    listed = await _listed(gpus, clock, name)
    return listed if listed is not None and isinstance(answer, AnswerLost) else answer


async def _listed(gpus: Gpus, clock: Clock, name: str) -> RentedGpu | None:
    """The GPU `name` once RunPod lists it, or None when it hasn't within LEFT_OUT_FOR."""
    until = clock.now() + LEFT_OUT_FOR
    while True:
        try:
            if (gpu := await gpus.named(name)) is not None:
                return gpu
        except RunPodFailed:
            log.exception("RunPod didn't say whether %s is rented; it is asked again", name)
        if clock.now() >= until:
            return None
        await clock.sleep(_ASKED_AGAIN_AFTER.total_seconds())


def _shares(to_hear: Sequence[str]) -> list[tuple[str, ...]]:
    """`to_hear` split across as few GPUs as end before RunPod stops them, as evenly as whole Clips allow, the larger
    shares first."""
    gpus = math.ceil(len(to_hear) / _CLIPS_PER_GPU)
    each, larger = divmod(len(to_hear), gpus)
    shares: list[tuple[str, ...]] = []
    for number in range(gpus):
        start = sum(len(share) for share in shares)
        shares.append(tuple(to_hear[start : start + each + (number < larger)]))
    return shares


def _said(rented: Sequence[tuple[RentedGpu, int]], folder: str) -> str:
    """What was rented, how long making them should take and cost, and where the logs are kept."""
    clips = sum(count for _, count in rented)
    each = [f"an {gpu.card} at ${gpu.dollars_per_hour:.2f} an hour for {_clips(count)}" for gpu, count in rented]
    hours = [(_START + _EACH_CLIP * count) / timedelta(hours=1) for _, count in rented]
    dollars = sum(Decimal(str(hour)) * gpu.dollars_per_hour for hour, (gpu, _) in zip(hours, rented, strict=True))
    return (
        f"Rented {len(rented)} GPU{'s' * (len(rented) != 1)} to hear {_clips(clips)}: {', and '.join(each)}. "
        f"The longest should take about {max(hours) * 60:.0f} minutes, about ${dollars:.2f} in all, and deletes itself once "
        f"done, or just before its 2-hour stop, keeping each Clip's Stored model outputs as it goes; a Clip it had no "
        f"time for is left for the next scripts/bench make-stored-model-outputs. Its log is kept on the Home shelf in "
        f"{folder}."
    )


def _clips(count: int) -> str:
    return f"{count} Clip{'s' * (count != 1)}"
