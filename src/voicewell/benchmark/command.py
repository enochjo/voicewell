import argparse
import asyncio
import os
import sys
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

import httpx2

from voicewell.benchmark import ROOMS, Stopped, StoredRoom
from voicewell.benchmark.playing import play
from voicewell.benchmark.reading import read
from voicewell.benchmark.renting import Renting, run_on_a_gpu
from voicewell.benchmark.report import report
from voicewell.benchmark.rooms.cloner import Cloner
from voicewell.benchmark.rooms.making import make
from voicewell.benchmark.rooms.script import read_script
from voicewell.gpus import Gpus, RunPodFailed, filled_in_by_runpod
from voicewell.gpus.runpod.adapter import RunPodAdapter
from voicewell.session.captions.writer import Writer
from voicewell.session.captions.writer.adapter import HaikuWriter
from voicewell.session.hearing.listener import Listener
from voicewell.shared.anthropic import Anthropic
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.home_shelf.adapter import TigrisHomeShelf
from voicewell.shared.settings import read_settings

__all__ = ["Outside", "Renting", "bench_command", "main"]


@dataclass(frozen=True)
class Outside:
    listener: Callable[[], Listener]
    writer: Callable[[], Writer]
    haiku: Callable[[], Anthropic]
    cloner: Callable[[Collection[str]], Cloner]
    renting: Callable[[], Renting]
    clock: Clock
    rooms: Path


@dataclass(frozen=True)
class _HaikuSettings:
    anthropic_api_key: str


@dataclass(frozen=True)
class _RentingSettings:
    runpod_api_key: str
    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str
    anthropic_key_runpod_secret: str
    huggingface_token_runpod_secret: str


def main() -> None:
    outside = Outside(_on_the_gpu, _haiku_writer, _haiku, _omnivoice, _renting, SystemClock(), ROOMS)
    try:
        asyncio.run(bench_command(sys.argv[1:], outside))
    except (Stopped, RunPodFailed) as stopped:
        sys.exit(str(stopped))


async def bench_command(arguments: Sequence[str], outside: Outside) -> None:
    parser = argparse.ArgumentParser(prog="scripts/bench", description="Has fresh readers follow recorded rooms.")
    jobs = parser.add_subparsers(required=True)
    scripts, rooms = "each room's script", "each room's files, without their endings"
    for name, job, does, given in (
        ("make", _make, "make rooms, on this machine's GPU", scripts),
        ("make-on-gpu", _make_on_a_gpu, "make rooms, on a GPU it rents and deletes", scripts),
        ("play-on-gpu", _play_on_a_gpu, "play rooms made before, on a GPU it rents and deletes", rooms),
        (
            "make-and-play-on-gpu",
            _make_and_play_on_a_gpu,
            "make rooms and play them, on a GPU it rents and deletes",
            scripts,
        ),
        ("play", _play, "play rooms through a real session, on this machine's GPU", rooms),
        ("read", _read, "have fresh readers say what they understood of rooms once played", rooms),
    ):
        one = jobs.add_parser(name, help=does)
        one.add_argument("files", nargs="+", type=Path, help=given)
        one.set_defaults(job=job)
    asked = parser.parse_args(arguments)
    if (working := asked.job(asked.files, outside)) is not None:
        await working


def _make(files: Sequence[Path], outside: Outside) -> None:
    scripts = [read_script(file) for file in files]
    cloner = outside.cloner({person.sounds_like for script in scripts for person in script.people})
    for script in scripts:
        room = make(script, cloner, outside.rooms)
        minutes, seconds = divmod(round(max(spoken.end for spoken in room.spoken)), 60)
        print(f"{script.name} is made: {len(room.spoken)} turns in {minutes}:{seconds:02}", flush=True)


async def _make_on_a_gpu(files: Sequence[Path], outside: Outside) -> None:
    makes = [read_script(file) for file in files]
    await run_on_a_gpu(outside.renting(), outside.rooms, makes=makes, plays=())


async def _play_on_a_gpu(files: Sequence[Path], outside: Outside) -> None:
    await run_on_a_gpu(outside.renting(), outside.rooms, makes=(), plays=[StoredRoom(file) for file in files])


async def _make_and_play_on_a_gpu(files: Sequence[Path], outside: Outside) -> None:
    makes = [read_script(file) for file in files]
    plays = [StoredRoom(outside.rooms / script.name) for script in makes]
    await run_on_a_gpu(outside.renting(), outside.rooms, makes=makes, plays=plays)


async def _play(files: Sequence[Path], outside: Outside) -> None:
    writer, listener = outside.writer(), outside.listener()
    for room in map(StoredRoom, files):
        room.keep_played(await play(room, listener, writer, clock=outside.clock))
        print(f"{room.name} is played", flush=True)


async def _read(files: Sequence[Path], outside: Outside) -> None:
    haiku, all_read = outside.haiku(), []
    try:
        for room in map(StoredRoom, files):
            its = await read(room.played(), haiku)
            room.keep_read(its)
            all_read.append(its)
    finally:
        if all_read:
            print(report(all_read))


def _on_the_gpu() -> Listener:
    from voicewell.session.hearing.listener.adapter import GpuListener

    return GpuListener()


def _haiku_writer() -> Writer:
    return HaikuWriter(_haiku())


def _haiku() -> Anthropic:
    api_key = read_settings(os.environ, _HaikuSettings).anthropic_api_key
    return Anthropic(api_key, SystemClock(), made=httpx2.AsyncHTTPTransport)


def _omnivoice(recordings: Collection[str]) -> Cloner:
    from voicewell.benchmark.rooms.cloner.adapter import OmniVoiceCloner

    return OmniVoiceCloner(recordings)


def _renting() -> Renting:
    settings, clock = read_settings(os.environ, _RentingSettings), SystemClock()
    return Renting(
        gpus=Gpus(RunPodAdapter(settings.runpod_api_key, httpx2.AsyncHTTPTransport), clock),
        shelf=TigrisHomeShelf(
            settings.tigris_home_bucket, key_id=settings.tigris_home_key_id, secret=settings.tigris_home_secret
        ),
        clock=clock,
        anthropic_api_key=filled_in_by_runpod(settings.anthropic_key_runpod_secret),
        hf_token=filled_in_by_runpod(settings.huggingface_token_runpod_secret),
    )
