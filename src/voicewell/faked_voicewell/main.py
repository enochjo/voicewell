import argparse
import asyncio

from voicewell.faked_voicewell.served import served
from voicewell.faked_voicewell.served_at_home import served_at_home

_CONVERSATION = (
    ("Ann", "Good morning everyone, shall we start?"),
    ("Bob", "Yes, I think we are all here."),
    ("Ann", "The train was late again this morning."),
    ("Bob", "It is always late when it rains."),
)


class _Asked(argparse.Namespace):
    port: int
    at_home: bool


def main() -> None:
    parser = argparse.ArgumentParser(prog="scripts/run-faked", description="Voicewell, all outside it faked.")
    parser.add_argument("--port", type=int, default=8080, help="the port to serve it at, 0 for any that is free")
    parser.add_argument("--at-home", action="store_true", help="serve what scripts/run-at-home runs instead")
    asked = parser.parse_args(namespace=_Asked())
    try:
        asyncio.run(_serve_at_home(asked.port) if asked.at_home else _serve(asked.port))
    except KeyboardInterrupt:
        print("Voicewell has stopped.")


async def _serve(port: int) -> None:
    async with served(port, _CONVERSATION) as voicewell:
        print(f"Open {voicewell.address} to try Voicewell. Ctrl-C stops it.", flush=True)
        await asyncio.Event().wait()


async def _serve_at_home(port: int) -> None:
    async with served_at_home(port, _CONVERSATION, kept_in=None) as voicewell:
        print(f"Open {voicewell.machine.host_link} to host. Ctrl-C stops it.", flush=True)
        await asyncio.Event().wait()
