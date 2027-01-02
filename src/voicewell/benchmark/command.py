import argparse
import asyncio
import os
import sys
from collections.abc import Awaitable, Callable, Collection, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import httpx2

from voicewell.benchmark import ROOMS, HaikuSettings, Stopped, StoredRoom
from voicewell.benchmark.playing import play
from voicewell.benchmark.reading import read
from voicewell.benchmark.renting import Renting, run_on_a_gpu
from voicewell.benchmark.report import report
from voicewell.benchmark.rooms import make, read_script
from voicewell.benchmark.rooms.cloner import Cloner
from voicewell.benchmark.timing import TimedGpu, timed, told
from voicewell.gpus import Gpus
from voicewell.gpus.runpod.adapter import runpod_with_the_clouds_key
from voicewell.session.listener import Listener
from voicewell.session.writer import ToRead, Writer
from voicewell.session.writer.adapter import PromptingWriter
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.home_shelf.adapter import TigrisHomeShelf
from voicewell.shared.settings import read_settings
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.translator import Haiku, Translator
from voicewell.shared.translator.adapter import translator_of
from voicewell.shared.wire import written

__all__ = ["Outside", "Renting", "bench_command", "main"]

_SHELF_BUCKET = "voicewell-benchmark"


@dataclass(frozen=True)
class Outside:
    listener: Callable[[], Listener]
    timed_gpu: Callable[[], TimedGpu]
    writer: Callable[[], Writer]
    haiku: Callable[[], Translator]
    cloner: Callable[[Collection[str]], Cloner]
    renting: Callable[[], Renting]
    clock: Clock
    rooms: Path


@dataclass(frozen=True)
class _ShelfSettings:
    benchmark_shelf_key_id: str
    benchmark_shelf_secret: str


class _BenchAsked(argparse.Namespace):
    files: Sequence[Path]
    job: Callable[[Sequence[Path], Outside], Awaitable[None] | None]


def main() -> None:
    outside = Outside(_on_the_gpu, _cuda_timed, _haiku_writer, _haiku, _omnivoice, _renting, SystemClock(), ROOMS)
    try:
        asyncio.run(bench_command(sys.argv[1:], outside))
    except Stopped as stopped:
        sys.exit(str(stopped))


async def bench_command(arguments: Sequence[str], outside: Outside) -> None:
    parser = argparse.ArgumentParser(
        prog="scripts/bench",
        description="Has fresh readers follow recorded rooms, and times the speech models as rooms play.",
    )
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
        ("play", _play, "play rooms through a real session, on this machine's NVIDIA GPU", rooms),
        ("time", _time, "time each ask of the models as rooms play, on this machine's NVIDIA GPU", rooms),
        ("time-on-gpu", _time_on_a_gpu, "time them on a GPU it rents and deletes", rooms),
        ("read", _read, "have fresh readers say what they understood of rooms once played", rooms),
    ):
        one = jobs.add_parser(name, help=does)
        one.add_argument("files", nargs="+", type=Path, help=given)
        one.set_defaults(job=job)
    asked = parser.parse_args(arguments, _BenchAsked())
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
    await run_on_a_gpu(outside.renting(), outside.rooms, makes=makes, plays=(), times=())


async def _play_on_a_gpu(files: Sequence[Path], outside: Outside) -> None:
    await run_on_a_gpu(outside.renting(), outside.rooms, makes=(), plays=[StoredRoom(file) for file in files], times=())


async def _make_and_play_on_a_gpu(files: Sequence[Path], outside: Outside) -> None:
    makes = [read_script(file) for file in files]
    plays = [StoredRoom(outside.rooms / script.name) for script in makes]
    await run_on_a_gpu(outside.renting(), outside.rooms, makes=makes, plays=plays, times=())


async def _play(files: Sequence[Path], outside: Outside) -> None:
    writer, listener = outside.writer(), outside.listener()
    for room in map(StoredRoom, files):
        room.keep_played(await play(room, listener, writer, clock=outside.clock))
        print(f"{room.name} is played", flush=True)


async def _time_on_a_gpu(files: Sequence[Path], outside: Outside) -> None:
    await run_on_a_gpu(outside.renting(), outside.rooms, makes=(), plays=(), times=[StoredRoom(file) for file in files])


async def _time(files: Sequence[Path], outside: Outside) -> None:
    gpu, writer = outside.timed_gpu(), FakeWriter(outside.clock, 0.0, suggests=_a_reading_not_heard)
    for room in map(StoredRoom, files):
        times = await timed(
            room, gpu, clock=outside.clock, play=partial(play, room, writer=writer, clock=outside.clock)
        )
        room.timed_file.write_text(written(times))
        print(told(times), flush=True)


def _a_reading_not_heard(request: ToRead) -> tuple[str, ...]:
    words = request.hearings[0].split()
    return (request.hearings[0], " ".join([*words[: len(words) // 2], *words[len(words) // 2 + 1 :]]))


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
    from voicewell.session.listener.adapter import load_listener
    from voicewell.session.listener.gpu import gpu_here

    return load_listener(SpeechModels(), gpu_here("half"), SystemClock())


def _cuda_timed() -> TimedGpu:
    from voicewell.benchmark.timing.adapter import CudaTimed

    return CudaTimed(SpeechModels(), SystemClock())


def _haiku_writer() -> Writer:
    return PromptingWriter(_haiku())


def _haiku() -> Translator:
    api_key = read_settings(os.environ, HaikuSettings).haiku_api_key
    return translator_of(Haiku(api_key), SystemClock(), made=httpx2.AsyncHTTPTransport)


def _omnivoice(recordings: Collection[str]) -> Cloner:
    from voicewell.benchmark.rooms.cloner.adapter import OmniVoiceCloner

    return OmniVoiceCloner(recordings)


def _renting() -> Renting:
    settings, clock = read_settings(os.environ, _ShelfSettings), SystemClock()
    return Renting(
        gpus=Gpus(runpod_with_the_clouds_key(), clock),
        shelf=TigrisHomeShelf(
            _SHELF_BUCKET, key_id=settings.benchmark_shelf_key_id, secret=settings.benchmark_shelf_secret
        ),
        clock=clock,
    )
