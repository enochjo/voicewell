import asyncio
import logging
import os

import httpx2
import uvicorn

from voicewell.session import Outside, Session
from voicewell.session.listener import Listener
from voicewell.session.listener.adapter import load_listener
from voicewell.session.listener.gpu import gpu_here
from voicewell.session.writer import Writer
from voicewell.session.writer.adapter import writer_of
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import SESSION_PORT, SessionOrder
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.serving import Listening, listens
from voicewell.shared.settings import log_to_output, read_settings
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.translator import Haiku, NoTranslator


def main() -> None:
    log_to_output(logging.INFO)
    order = read_settings(os.environ, SessionOrder)
    listener = load_listener(read_settings(os.environ, SpeechModels), gpu_here("half"), SystemClock())
    writer = writer_of(Haiku(order.anthropic_api_key), SystemClock(), made=httpx2.AsyncHTTPTransport)
    asyncio.run(serve(order, listener, writer, listening=listens(SESSION_PORT)))


async def serve(
    order: SessionOrder, listener: Listener, writer: Writer | NoTranslator, *, listening: Listening
) -> None:
    outside = Outside(listener, writer, FrontDeskOverTheWeb(order, httpx2.AsyncHTTPTransport), SystemClock())
    session = Session(outside, order.keys, end_by=order.end_by)
    web = session.web
    server = uvicorn.Server(uvicorn.Config(web, timeout_graceful_shutdown=10))
    async with asyncio.TaskGroup() as running:
        running.create_task(server.serve(list(listening)))
        await session.run()
        server.should_exit = True
