import argparse
import asyncio
import os
from collections.abc import Sequence
from pathlib import Path

import httpx2

from voicewell.benchmark import Played
from voicewell.benchmark.playing import play
from voicewell.benchmark.reading import read, table
from voicewell.benchmark.rooms import command as rooms
from voicewell.session import shipped_config
from voicewell.session.phones.captions.writer.adapter import HaikuWriter
from voicewell.session.phones.captions.writer.anthropic import Anthropic
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.wire import read_any_version, written


def main() -> None:
    parser = argparse.ArgumentParser(prog="scripts/bench", description="Has fresh readers follow recorded rooms.")
    parser.add_argument(
        "job",
        choices=(*rooms.JOBS, "play", "read"),
        help="make rooms from scripts, play rooms, or have readers read what was shown; -on-gpu rents one to do it",
    )
    parser.add_argument("rooms", nargs="+", type=Path, help="each script, or each room's files without their endings")
    asked = parser.parse_args()
    if asked.job in rooms.JOBS:
        rooms.main(asked.job, asked.rooms)
        return
    key = os.environ["ANTHROPIC_API_KEY"]
    asyncio.run(_play(asked.rooms, key) if asked.job == "play" else _read(asked.rooms, key))


async def _play(rooms: Sequence[Path], key: str) -> None:
    from voicewell.session.hearing.listener.adapter import GpuListener

    clock, listener = SystemClock(), GpuListener()
    for room in rooms:
        writer = HaikuWriter(key, clock, shipped_config().captions, made=httpx2.AsyncHTTPTransport)
        room.with_suffix(".played").write_text(written(await play(room, listener, writer, clock=clock)))
        print(f"{room.stem} is played", flush=True)


async def _read(rooms: Sequence[Path], key: str) -> None:
    played = [read_any_version(room.with_suffix(".played").read_text(), Played) for room in rooms]
    haiku = Anthropic(key, SystemClock(), model=shipped_config().captions.model, made=httpx2.AsyncHTTPTransport)
    print(table(await read(played, haiku)))
