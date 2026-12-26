import asyncio
import json
import logging
import math
from collections.abc import Mapping, Sequence
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from voicewell.benchmark.machine import Machine, Stopped
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.benchmark.stored_outputs.on_the_gpu import HearingOrder
from voicewell.benchmark.test_set import Clip
from voicewell.gpus import (
    ENDS_ITSELF_AFTER,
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
_RENTALS = "model-outputs-rentals"
_OURS = "voicewell-benchmark-"
_ASKED_AGAIN_AFTER = timedelta(seconds=10)

_EACH_CLIP = timedelta(seconds=112)
_EACH_CLIP_AT_WORST = _EACH_CLIP * 1.25
_START = timedelta(minutes=15)
_CLIPS_PER_GPU = (LONGEST_RUN - _START) // _EACH_CLIP_AT_WORST
_STOP = f"{LONGEST_RUN // timedelta(hours=1)}-hour stop"


def hear_on_gpus(
    machine: Machine, clips: Sequence[Clip], shipped: Config, gpus: Gpus, secrets: Mapping[str, str]
) -> str:
    with machine.turn("scripts/bench make-stored-model-outputs"):
        if hearing := asyncio.run(_hearing(gpus)):
            return _under_way(hearing, machine.clock)
        replaying = StoredModelOutputsOnShelf(machine).replaying(clips, shipped)
        to_hear = [clip for clip in clips if clip.name not in replaying]
        if not to_hear:
            return "Every Clip already has Stored model outputs that replay, so no GPU was rented."
        return _rented_for(to_hear, machine, gpus, secrets)


def _rented_for(to_hear: Sequence[Clip], machine: Machine, gpus: Gpus, secrets: Mapping[str, str]) -> str:
    rental = machine.new_folder(machine.benchmark_folder / _RENTALS, f"{machine.clock.now():%Y-%m-%d-%H%M%S}").name
    folder = f"{_RENTALS}/{rental}/"
    machine.shelf.put(f"{folder}{_CODE}", packed_code())
    rented: list[tuple[RentedGpu, int]] = []
    for number, share in enumerate(_shares(to_hear), start=1):
        ends_by = machine.clock.now() + ENDS_ITSELF_AFTER
        order = HearingOrder(share[0].source_languages[0], json.dumps([clip.name for clip in share]), ends_by)
        environment = {
            **secrets,
            **as_environment(order),
            "RENTAL_FOLDER": machine.shelf.address(folder),
            "RENTAL_LOG": f"gpu-{number}.log",
            "HEARING_STOPPED_AT": str(math.floor(ends_by.timestamp())),
        }
        name = f"{_OURS}{rental}-{number}"
        match asyncio.run(_rented(gpus, machine.clock, name, environment)):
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
    try:
        listed = await gpus.rented()
    except RunPodFailed as failed:
        raise Stopped(
            f"RunPod didn't say which GPUs are hearing Clips already, so none was rented: try again in a while ({failed})."
        ) from failed
    return [gpu for gpu in listed if gpu.name.startswith(_OURS) and gpu.state is not GpuState.STOPPED]


def _under_way(hearing: Sequence[RentedGpu], clock: Clock) -> str:
    each = [
        f"{gpu.name}, an {gpu.card} at ${gpu.dollars_per_hour:.2f} an hour, rented "
        f"{(clock.now() - gpu.rented_at) // timedelta(minutes=1)} minutes ago"
        for gpu in hearing
    ]
    return (
        f"Clips are being heard already, so no GPU was rented. Still hearing: {'; '.join(each)}. Each deletes itself once "
        f"done, or just before its {_STOP}; run this again then, for any Clip left."
    )


async def _rented(
    gpus: Gpus, clock: Clock, name: str, environment: Mapping[str, str]
) -> RentedGpu | NoGpu | AnswerLost:
    job = GpuJob(name, SESSION_MEMORY_GB, _START_SCRIPT, lambda _card: environment)
    answer = await gpus.rent(job, lambda _card: None)
    if isinstance(answer, NoGpu):
        return answer
    listed = await _listed(gpus, clock, name)
    return listed if listed is not None and isinstance(answer, AnswerLost) else answer


async def _listed(gpus: Gpus, clock: Clock, name: str) -> RentedGpu | None:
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


def _shares(to_hear: Sequence[Clip]) -> list[tuple[Clip, ...]]:
    gpus = math.ceil(len(to_hear) / _CLIPS_PER_GPU)
    each, larger = divmod(len(to_hear), gpus)
    shares: list[tuple[Clip, ...]] = []
    for number in range(gpus):
        start = sum(len(share) for share in shares)
        shares.append(tuple(to_hear[start : start + each + (number < larger)]))
    return shares


def _said(rented: Sequence[tuple[RentedGpu, int]], folder: str) -> str:
    clips = sum(count for _, count in rented)
    each = [f"an {gpu.card} at ${gpu.dollars_per_hour:.2f} an hour for {_clips(count)}" for gpu, count in rented]
    hours = [(_START + _EACH_CLIP * count) / timedelta(hours=1) for _, count in rented]
    dollars = sum(Decimal(str(hour)) * gpu.dollars_per_hour for hour, (gpu, _) in zip(hours, rented, strict=True))
    return (
        f"Rented {len(rented)} GPU{'s' * (len(rented) != 1)} to hear {_clips(clips)}: {', and '.join(each)}. "
        f"The longest should take about {max(hours) * 60:.0f} minutes, about ${dollars:.2f} in all, and deletes itself once "
        f"done, or just before its {_STOP}, keeping each Clip's Stored model outputs as it goes; a Clip it had no "
        f"time for is left for the next scripts/bench make-stored-model-outputs. Its log is kept on the Home shelf in "
        f"{folder}."
    )


def _clips(count: int) -> str:
    return f"{count} Clip{'s' * (count != 1)}"
