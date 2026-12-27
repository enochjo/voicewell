import asyncio
import os
import sys
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

import httpx2

from voicewell.benchmark.rooms import ROOMS, Stopped
from voicewell.benchmark.rooms.cloner import Cloner
from voicewell.benchmark.rooms.making import make
from voicewell.benchmark.rooms.renting import Errand, Renting, run_on_a_gpu
from voicewell.benchmark.rooms.script import read_script
from voicewell.gpus import Gpus, RunPodFailed, filled_in_by_runpod
from voicewell.gpus.runpod.adapter import RunPodAdapter
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.home_shelf.adapter import TigrisHomeShelf
from voicewell.shared.settings import read_settings

__all__ = ["JOBS", "Outside", "Renting", "Stopped", "main", "run_job"]

JOBS = ("make", "make-on-gpu", "play-on-gpu", "make-and-play-on-gpu")


@dataclass(frozen=True)
class Outside:
    cloner: Callable[[Collection[str]], Cloner]
    renting: Callable[[], Renting]
    rooms: Path


@dataclass(frozen=True)
class _RentingSettings:
    runpod_api_key: str
    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str
    anthropic_key_runpod_secret: str
    huggingface_token_runpod_secret: str


def main(job: str, files: Sequence[Path]) -> None:
    try:
        asyncio.run(run_job(job, files, Outside(_omnivoice, _renting, ROOMS)))
    except (Stopped, RunPodFailed) as stopped:
        sys.exit(str(stopped))


async def run_job(job: str, files: Sequence[Path], outside: Outside) -> None:
    if job == "make":
        _make(files, outside)
    else:
        await run_on_a_gpu(_errand(job, files), outside.renting(), outside.rooms)


def _make(files: Sequence[Path], outside: Outside) -> None:
    scripts = [read_script(file) for file in files]
    cloner = outside.cloner({person.sounds_like for script in scripts for person in script.people})
    for script in scripts:
        room = make(script, cloner, outside.rooms)
        minutes, seconds = divmod(round(max(spoken.end for spoken in room.spoken)), 60)
        print(f"{script.name} is made: {len(room.spoken)} turns in {minutes}:{seconds:02}", flush=True)


def _errand(job: str, files: Sequence[Path]) -> Errand:
    names = tuple(file.stem for file in files)
    if job == "play-on-gpu":
        kept = [file.with_suffix(ending) for file in files for ending in (".flac", ".json")]
        return Errand({f"{ROOMS}/{each.name}": each.read_bytes() for each in kept}, makes=(), plays=names)
    for file in files:
        read_script(file)
    given = {f"given/{file.name}": file.read_bytes() for file in files}
    return Errand(given, makes=names, plays=names if job == "make-and-play-on-gpu" else ())


def _omnivoice(recordings: Collection[str]) -> Cloner:
    from voicewell.benchmark.rooms.cloner.adapter import OmniVoiceCloner

    return OmniVoiceCloner(recordings)


def _renting() -> Renting:
    settings, clock = read_settings(os.environ, _RentingSettings), SystemClock()
    return Renting(
        gpus=Gpus(RunPodAdapter(settings.runpod_api_key, httpx2.AsyncHTTPTransport), clock),
        shelf=TigrisHomeShelf(
            settings.tigris_home_bucket,
            folder="",
            key_id=settings.tigris_home_key_id,
            secret=settings.tigris_home_secret,
        ),
        clock=clock,
        anthropic_api_key=filled_in_by_runpod(settings.anthropic_key_runpod_secret),
        hf_token=filled_in_by_runpod(settings.huggingface_token_runpod_secret),
    )
