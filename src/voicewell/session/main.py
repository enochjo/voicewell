import asyncio
import logging
import os

import httpx2
import uvicorn
from starlette.applications import Starlette

from voicewell.session import Outside, Session
from voicewell.session.config import shipped_config
from voicewell.session.hearing.listener import Listener
from voicewell.session.hearing.listener.adapter import GpuListener
from voicewell.session.phones.captions.writer import Writer
from voicewell.session.phones.captions.writer.adapter import HaikuWriter
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import SESSION_PORT, SessionOrder
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.settings import log_to_output, read_settings


def main() -> None:
    log_to_output(logging.INFO)
    order = read_settings(os.environ, SessionOrder)
    writer = HaikuWriter(
        order.anthropic_api_key, SystemClock(), shipped_config().captions, made=httpx2.AsyncHTTPTransport
    )
    asyncio.run(serve(order, GpuListener(), writer, port=SESSION_PORT))


async def serve(order: SessionOrder, listener: Listener, writer: Writer, *, port: int) -> None:
    outside = Outside(listener, writer, FrontDeskOverTheWeb(order, httpx2.AsyncHTTPTransport), SystemClock())
    session = Session(outside, order, shipped_config())
    web = Starlette(routes=session.routes)
    server = uvicorn.Server(uvicorn.Config(web, host="0.0.0.0", port=port, timeout_graceful_shutdown=10))
    async with asyncio.TaskGroup() as running:
        running.create_task(server.serve())
        await session.run()
        server.should_exit = True
