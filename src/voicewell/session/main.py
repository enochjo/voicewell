import asyncio
import logging
import os

import httpx2
import uvicorn
from starlette.applications import Starlette

from voicewell.session import Outside, Session, shipped_config
from voicewell.session.phones.captions.writer.adapter import HaikuWriter
from voicewell.session.hearing import Listener
from voicewell.session.hearing.listener.adapter import GpuListener
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import SESSION_PORT, SessionOrder
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.settings import log_to_output, read_settings


def main() -> None:
    log_to_output(logging.INFO)
    order = read_settings(os.environ, SessionOrder)
    asyncio.run(serve(order, GpuListener(), port=SESSION_PORT))


async def serve(order: SessionOrder, listener: Listener, *, port: int) -> None:
    clock, config = SystemClock(), shipped_config()
    writer = HaikuWriter(order.anthropic_api_key, clock, config.captions, made=httpx2.AsyncHTTPTransport)
    outside = Outside(listener, writer, FrontDeskOverTheWeb(order, httpx2.AsyncHTTPTransport), clock)
    session = Session(outside, order, config)
    web = Starlette(routes=session.routes)
    server = uvicorn.Server(uvicorn.Config(web, host="0.0.0.0", port=port, timeout_graceful_shutdown=10))
    async with asyncio.TaskGroup() as running:
        running.create_task(server.serve())
        await session.run()
        server.should_exit = True
