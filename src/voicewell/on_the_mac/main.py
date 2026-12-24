"""scripts/run-on-the-mac: serves the faked Voicewell to try in a browser."""

import argparse
import asyncio
import contextlib

from voicewell.on_the_mac.served import served

# What is said over and over in every session: who says it, and their words.
CONVERSATION = (
    ("Ann", "good morning everyone, shall we start?"),
    ("Bob", "yes, I think we are all here."),
    ("Ann", "the train was late again this morning."),
    ("Bob", "it is always late when it rains."),
)


def main() -> None:
    """Serves the faked Voicewell until stopped, saying where once it can be opened. Only this Mac can reach it."""
    parser = argparse.ArgumentParser(prog="scripts/run-on-the-mac", description="Voicewell, all outside it faked.")
    parser.add_argument("--port", type=int, default=8080, help="the port to serve it at, 0 for any that is free")
    words = parser.parse_args()
    # Ctrl-C is how it is stopped, so no failure to show.
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_serve(words.port))


async def _serve(port: int) -> None:
    async with served(port, CONVERSATION) as voicewell:
        print(f"Open {voicewell.address} to try Voicewell. Ctrl-C stops it.", flush=True)
        await asyncio.Event().wait()
