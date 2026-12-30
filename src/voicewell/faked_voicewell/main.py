import argparse
import asyncio

from voicewell.faked_voicewell.served import served

_CONVERSATION = (
    ("Ann", "Good morning everyone, shall we start?"),
    ("Bob", "Yes, I think we are all here."),
    ("Ann", "The train was late again this morning."),
    ("Bob", "It is always late when it rains."),
)


class _Port(argparse.Namespace):
    port: int


def main() -> None:
    parser = argparse.ArgumentParser(prog="scripts/run-faked", description="Voicewell, all outside it faked.")
    parser.add_argument("--port", type=int, default=8080, help="the port to serve it at, 0 for any that is free")
    words = parser.parse_args(namespace=_Port())
    try:
        asyncio.run(_serve(words.port))
    except KeyboardInterrupt:
        print("Voicewell has stopped.")


async def _serve(port: int) -> None:
    async with served(port, _CONVERSATION) as voicewell:
        print(f"Open {voicewell.address} to try Voicewell. Ctrl-C stops it.", flush=True)
        await asyncio.Event().wait()
