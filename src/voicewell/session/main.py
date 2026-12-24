"""The program a session's GPU runs, from the Front desk's start script: it serves the one session its GPU was rented for,
then exits, so that the GPU can go."""

import asyncio
import os

import httpx2
import uvicorn
from starlette.applications import Starlette

from voicewell.session import HowPlayed, Outside, Session, as_shipped
from voicewell.session.bubbles.translator.adapter import HaikuTranslator
from voicewell.session.hearing import Listener
from voicewell.session.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.session.watcher import NOBODY
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import SESSION_PORT, SessionOrder
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.settings import log_to_output, read_settings


def main() -> None:
    """Runs the session until it has ended. Stops first naming each setting that is missing or wrong, and before serving,
    saying why, when the machine has no working GPU."""
    log_to_output()
    order, how = read_settings(os.environ, SessionOrder), as_shipped()
    asyncio.run(serve(order, how, GpuListener(GpuModels(), off_the_loop=True), SESSION_PORT))


async def serve(order: SessionOrder, how: HowPlayed, listener: Listener, port: int) -> None:
    """Serves the session `order` asks for to its Phones at `port`, hearing through `listener`, until it has ended."""
    clock = SystemClock()
    outside = Outside(
        listener,
        HaikuTranslator(order.anthropic_api_key, clock, how.config.translation),
        FrontDeskOverTheWeb(order, httpx2.AsyncHTTPTransport),
        clock,
        decoding=None,
    )
    session = Session(outside, order, how, NOBODY)
    # A Phone slow to let go of its connection never keeps the GPU, and its bill, running long after the session ended.
    server = uvicorn.Server(
        uvicorn.Config(Starlette(routes=session.routes), host="0.0.0.0", port=port, timeout_graceful_shutdown=10)
    )
    async with asyncio.TaskGroup() as running:
        running.create_task(server.serve())
        await session.run()
        server.should_exit = True
