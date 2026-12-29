import argparse
import asyncio
from dataclasses import dataclass

from voicewell.faked_voicewell.served import served
from voicewell.shared.settings import read_command

_CONVERSATION = (
    ("Ann", "Good morning everyone, shall we start?"),
    ("Bob", "Yes, I think we are all here."),
    ("Ann", "The train was late again this morning."),
    ("Bob", "It is always late when it rains."),
)


@dataclass(frozen=True)
class _Words:
    port: int


def main() -> None:
    parser = argparse.ArgumentParser(prog="scripts/run-faked", description="Voicewell, all outside it faked.")
    parser.add_argument("--port", default="8080", help="the port to serve it at, 0 for any that is free")
    words = read_command(parser, parser.parse_args(), _Words)
    try:
        asyncio.run(_serve(words.port))
    except KeyboardInterrupt:
        print("Voicewell has stopped.")


async def _serve(port: int) -> None:
    async with served(port, _CONVERSATION) as voicewell:
        print(f"Open {voicewell.address} to try Voicewell. Ctrl-C stops it.", flush=True)
        await asyncio.Event().wait()
