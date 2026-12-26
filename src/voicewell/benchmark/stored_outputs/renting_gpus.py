import asyncio
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from voicewell.benchmark.machine import Machine, Stopped
from voicewell.benchmark.said import counted
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.benchmark.stored_outputs.on_the_gpu import HearingOrder
from voicewell.benchmark.test_set import Clip
from voicewell.gpus import (
    ENDS_ITSELF_AFTER,
    LONGEST_RUN,
    GpuJob,
    Gpus,
    GpuState,
    NoGpu,
    RentedGpu,
    RunPodFailed,
    packed_code,
)
from voicewell.session.config import shipped_config
from voicewell.shared.clock import Clock
from voicewell.shared.settings import as_environment

_START_SCRIPT = (Path(__file__).parent / "job.sh").read_text()
_CODE = "code.tar.gz"
_RENTALS = "model-outputs-rentals"
_OURS = "voicewell-benchmark-"

_EACH_CLIP = timedelta(seconds=112)
_EACH_CLIP_AT_WORST = _EACH_CLIP * 1.25
_START = timedelta(minutes=15)
_CLIPS_PER_GPU = (LONGEST_RUN - _START) // _EACH_CLIP_AT_WORST
_STOP = f"{LONGEST_RUN // timedelta(hours=1)}-hour stop"


@dataclass(frozen=True)
class Renting:
    gpus: Gpus
    secrets: Mapping[str, str]


@dataclass(frozen=True)
class _Rented:
    gpu: RentedGpu
    clips: int


def hear_on_gpus(machine: Machine, clips: Sequence[Clip], renting: Renting) -> str:
    with machine.turn("scripts/bench make-stored-model-outputs"):
        if hearing := asyncio.run(_hearing(renting.gpus)):
            return _under_way(hearing, machine.clock)
        replaying = StoredModelOutputsOnShelf(machine).replaying(clips, shipped_config())
        to_hear = [clip for clip in clips if clip.name not in replaying]
        if not to_hear:
            return "Every Clip already has Stored model outputs that replay, so no GPU was rented."
        return _rented_for(to_hear, machine, renting)


def _rented_for(to_hear: Sequence[Clip], machine: Machine, renting: Renting) -> str:
    rental = machine.new_folder(machine.benchmark_folder / _RENTALS, f"{machine.clock.now():%Y-%m-%d-%H%M%S}").name
    folder = f"{_RENTALS}/{rental}/"
    machine.shelf.put(f"{folder}{_CODE}", packed_code())
    rented: list[_Rented] = []
    for number, share in enumerate(_shares(to_hear), start=1):
        ends_by = machine.clock.now() + ENDS_ITSELF_AFTER
        order = HearingOrder(share[0].language, json.dumps([clip.name for clip in share]), ends_by)
        environment = {
            **renting.secrets,
            **as_environment(order),
            "RENTAL_FOLDER": machine.shelf.address(folder),
            "RENTAL_LOG": f"gpu-{number}.log",
            "HEARING_STOPPED_AT": str(math.floor(ends_by.timestamp())),
        }
        name = f"{_OURS}{rental}-{number}"
        match asyncio.run(_rented(renting.gpus, name, environment)):
            case RentedGpu() as gpu:
                rented.append(_Rented(gpu, len(share)))
            case NoGpu(why):
                never_said = (
                    f"RunPod didn't say whether it rented {name}, nor has it listed it since, so no more were rented. "
                    "Run this again in a while: it rents none while one is still hearing."
                )
                raise Stopped(" ".join([why or never_said, *([_said(rented, folder)] if rented else [])]))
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


async def _rented(gpus: Gpus, name: str, environment: Mapping[str, str]) -> RentedGpu | NoGpu:
    rental = await gpus.rent(GpuJob(name, _START_SCRIPT, environment), lambda _card: None)
    if isinstance(rental, RentedGpu):
        await gpus.found(name)
    return rental


def _shares(to_hear: Sequence[Clip]) -> list[tuple[Clip, ...]]:
    gpus = math.ceil(len(to_hear) / _CLIPS_PER_GPU)
    each, larger = divmod(len(to_hear), gpus)
    shares: list[tuple[Clip, ...]] = []
    for number in range(gpus):
        start = sum(len(share) for share in shares)
        shares.append(tuple(to_hear[start : start + each + (number < larger)]))
    return shares


def _said(rented: Sequence[_Rented], folder: str) -> str:
    clips = sum(each.clips for each in rented)
    each = [
        f"an {one.gpu.card} at ${one.gpu.dollars_per_hour:.2f} an hour for {counted(one.clips, 'Clip')}"
        for one in rented
    ]
    hours = [(_START + _EACH_CLIP * one.clips) / timedelta(hours=1) for one in rented]
    dollars = sum(Decimal(str(hour)) * one.gpu.dollars_per_hour for hour, one in zip(hours, rented, strict=True))
    return (
        f"Rented {counted(len(rented), 'GPU')} to hear {counted(clips, 'Clip')}: {', and '.join(each)}. "
        f"The longest should take about {max(hours) * 60:.0f} minutes, about ${dollars:.2f} in all, and deletes itself once "
        f"done, or just before its {_STOP}, keeping each Clip's Stored model outputs as it goes; a Clip it had no "
        f"time for is left for the next scripts/bench make-stored-model-outputs. Its log is kept on the Home shelf in "
        f"{folder}."
    )
