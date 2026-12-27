import argparse
import asyncio
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import httpx2

from voicewell.benchmark import Played
from voicewell.benchmark.playing import play
from voicewell.benchmark.reading import read, report
from voicewell.benchmark.rooms import command as rooms
from voicewell.session import shipped_config
from voicewell.session.config import SHIPPED_CONFIG, CaptionEntries, ConfigProblems, read_config
from voicewell.session.hearing import Listener
from voicewell.session.phones.captions.writer import Writer
from voicewell.session.phones.captions.writer.adapter import HaikuWriter
from voicewell.shared.anthropic import Anthropic
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.wire import read_any_version, written


@dataclass(frozen=True)
class Outside:
    listener: Callable[[], Listener]
    writer: Callable[[CaptionEntries], Writer]
    haiku: Anthropic
    clock: Clock


def main() -> None:
    asked = asked_for(sys.argv[1:])
    if asked.job in rooms.JOBS:
        rooms.main(asked.job, asked.rooms)
        return
    key, clock, made = os.environ["ANTHROPIC_API_KEY"], SystemClock(), httpx2.AsyncHTTPTransport
    outside = Outside(
        _on_the_gpu,
        lambda entries: HaikuWriter(key, clock, entries, made=made),
        Anthropic(key, clock, model=shipped_config().captions.model, made=made),
        clock,
    )
    asyncio.run(bench_command(asked, outside))


def _on_the_gpu() -> Listener:
    from voicewell.session.hearing.listener.adapter import GpuListener

    return GpuListener()


def asked_for(arguments: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="scripts/bench", description="Has fresh readers follow recorded rooms.")
    jobs = parser.add_subparsers(dest="job", required=True)
    for name in rooms.JOBS:
        where = ", on a GPU it rents and deletes" if name.endswith("-on-gpu") else ""
        does = name.removesuffix("-on-gpu").replace("-", " ")
        job = jobs.add_parser(name, help=f"{does} rooms{where}")
        job.add_argument("rooms", nargs="+", type=Path, help="each script, or each room's files without their endings")
    playing = jobs.add_parser("play", help="play rooms through a real session, on this machine's GPU")
    playing.add_argument(
        "--config", type=Path, default=SHIPPED_CONFIG, help="the Config to play by, if not the shipped"
    )
    reading = jobs.add_parser("read", help="have fresh readers say what they understood of rooms once played")
    for job in (playing, reading):
        job.add_argument("rooms", nargs="+", type=Path, help="each room's files, without their endings")
    return parser.parse_args(arguments)


async def bench_command(asked: argparse.Namespace, outside: Outside) -> None:
    if asked.job == "play":
        await _play(asked.rooms, asked.config, outside)
    else:
        await _read(asked.rooms, outside.haiku)


async def _play(rooms: Sequence[Path], config_file: Path, outside: Outside) -> None:
    try:
        config = read_config(config_file)
    except ConfigProblems as problems:
        sys.exit(problems.said(str(config_file)))
    listener = outside.listener()
    for room in rooms:
        played = await play(room, listener, outside.writer(config.captions), config=config, clock=outside.clock)
        room.with_suffix(".played").write_text(written(played))
        print(f"{room.stem} is played", flush=True)


async def _read(rooms: Sequence[Path], haiku: Anthropic) -> None:
    all_read = []
    for room in rooms:
        its = await read(read_any_version(room.with_suffix(".played").read_text(), Played), haiku)
        room.with_suffix(".read").write_text(written(its))
        all_read.append(its)
    print(report(all_read))
