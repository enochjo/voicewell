import argparse
import asyncio
import os
import sys
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import httpx2

from voicewell.benchmark import ROOMS, Stopped, StoredRoom
from voicewell.benchmark.playing import play
from voicewell.benchmark.reading import read
from voicewell.benchmark.renting import Renting, run_on_a_gpu
from voicewell.benchmark.report import report
from voicewell.benchmark.rooms.cloner import Cloner
from voicewell.benchmark.rooms.making import make
from voicewell.benchmark.rooms.script import Script, read_script
from voicewell.gpus import Gpus, RunPodFailed, filled_in_by_runpod
from voicewell.gpus.runpod.adapter import RunPodAdapter
from voicewell.session import shipped_config
from voicewell.session.config import SHIPPED_CONFIG, CaptionEntries, ConfigProblems, read_config
from voicewell.session.hearing import Listener
from voicewell.session.phones.captions.writer import Writer
from voicewell.session.phones.captions.writer.adapter import HaikuWriter
from voicewell.shared.anthropic import Anthropic
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.home_shelf.adapter import TigrisHomeShelf
from voicewell.shared.settings import read_settings

__all__ = ["Outside", "Renting", "bench_command", "main"]


type _Job = Literal["make", "make-on-gpu", "play-on-gpu", "make-and-play-on-gpu", "play", "read"]


@dataclass(frozen=True)
class Outside:
    listener: Callable[[], Listener]
    writer: Callable[[CaptionEntries], Writer]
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
    asked = _asked_for(arguments)
    files: Sequence[Path] = asked.rooms
    job: _Job = asked.job
    match job:
        case "make":
            _make([read_script(file) for file in files], outside)
        case "make-on-gpu":
            await _on_a_gpu(outside, makes=files, plays=())
        case "play-on-gpu":
            await _on_a_gpu(outside, makes=(), plays=files)
        case "make-and-play-on-gpu":
            await _on_a_gpu(outside, makes=files, plays=files)
        case "play":
            await _play([StoredRoom(file) for file in files], asked.config, outside)
        case "read":
            await _read([StoredRoom(file) for file in files], outside.haiku())


def _asked_for(arguments: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="scripts/bench", description="Has fresh readers follow recorded rooms.")
    jobs = parser.add_subparsers(dest="job", required=True)
    scripts, rooms = "each room's script", "each room's files, without their endings"
    for job, does, given in (
        ("make", "make rooms, on this machine's GPU", scripts),
        ("make-on-gpu", "make rooms, on a GPU it rents and deletes", scripts),
        ("play-on-gpu", "play rooms made before, on a GPU it rents and deletes", rooms),
        ("make-and-play-on-gpu", "make rooms and play them, on a GPU it rents and deletes", scripts),
        ("play", "play rooms through a real session, on this machine's GPU", rooms),
        ("read", "have fresh readers say what they understood of rooms once played", rooms),
    ):
        asked = jobs.add_parser(job, help=does)
        asked.add_argument("rooms", nargs="+", type=Path, help=given)
        if job == "play":
            asked.add_argument(
                "--config", type=Path, default=SHIPPED_CONFIG, help="the Config to play by, if not the shipped"
            )
    return parser.parse_args(arguments)


def _make(scripts: Sequence[Script], outside: Outside) -> None:
    cloner = outside.cloner({person.sounds_like for script in scripts for person in script.people})
    for script in scripts:
        room = make(script, cloner, outside.rooms)
        minutes, seconds = divmod(round(max(spoken.end for spoken in room.spoken)), 60)
        print(f"{script.name} is made: {len(room.spoken)} turns in {minutes}:{seconds:02}", flush=True)


async def _on_a_gpu(outside: Outside, *, makes: Sequence[Path], plays: Sequence[Path]) -> None:
    for script in makes:
        read_script(script)
    await run_on_a_gpu(outside.renting(), outside.rooms, makes=makes, plays=plays)


async def _play(rooms: Sequence[StoredRoom], config_file: Path, outside: Outside) -> None:
    try:
        config = read_config(config_file)
    except ConfigProblems as problems:
        raise Stopped(problems.said(str(config_file))) from problems
    writer, listener = outside.writer(config.captions), outside.listener()
    for room in rooms:
        room.keep_played(await play(room, listener, writer, config=config, clock=outside.clock))
        print(f"{room.name} is played", flush=True)


async def _read(rooms: Sequence[StoredRoom], haiku: Anthropic) -> None:
    all_read = []
    try:
        for room in rooms:
            its = await read(room.played(), haiku)
            room.keep_read(its)
            all_read.append(its)
    finally:
        if all_read:
            print(report(all_read))


def _on_the_gpu() -> Listener:
    from voicewell.session.hearing.listener.adapter import GpuListener

    return GpuListener()


def _haiku_writer(entries: CaptionEntries) -> Writer:
    return HaikuWriter(_anthropic_api_key(), SystemClock(), entries, made=httpx2.AsyncHTTPTransport)


def _haiku() -> Anthropic:
    model = shipped_config().captions.model
    return Anthropic(_anthropic_api_key(), SystemClock(), model=model, made=httpx2.AsyncHTTPTransport)


def _anthropic_api_key() -> str:
    return read_settings(os.environ, _HaikuSettings).anthropic_api_key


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
