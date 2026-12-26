import asyncio
import logging
import os
from typing import override

import httpx2
import uvicorn
from starlette.applications import Starlette

from voicewell.session import HowPlayed, Outside, Session, as_shipped
from voicewell.session.bubbles import load_glotlid
from voicewell.session.bubbles.punctuator import Punctuator
from voicewell.session.bubbles.punctuator.adapter import GpuPunctuator
from voicewell.session.bubbles.translator.adapter import HaikuTranslator
from voicewell.session.hearing import Listener
from voicewell.session.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.session.transcript import NothingRemembered
from voicewell.session.watcher import NOBODY
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import SESSION_PORT, SessionOrder
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.settings import log_to_output, read_settings


class _Server(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, over: asyncio.Event) -> None:
        super().__init__(config)
        self._over = over

    @override
    async def on_tick(self, counter: int) -> bool:
        return await super().on_tick(counter) or self._over.is_set()


def main() -> None:
    log_to_output(logging.INFO)
    order, how = read_settings(os.environ, SessionOrder), as_shipped()
    listener = GpuListener(GpuModels(), SystemClock(), off_the_loop=True)
    asyncio.run(serve(order, how, listener, GpuPunctuator(), SESSION_PORT))


async def serve(order: SessionOrder, how: HowPlayed, listener: Listener, punctuator: Punctuator, port: int) -> None:
    clock = SystemClock()
    outside = Outside(
        listener,
        HaikuTranslator(order.anthropic_api_key, clock, how.config.translation, httpx2.AsyncHTTPTransport),
        FrontDeskOverTheWeb(order, httpx2.AsyncHTTPTransport),
        clock,
        decoding=NothingRemembered(),
        punctuator=punctuator,
        load_glotlid=load_glotlid,
    )
    session = Session(outside, order, how, NOBODY)
    over = asyncio.Event()
    web = Starlette(routes=session.routes)
    server = _Server(uvicorn.Config(web, host="0.0.0.0", port=port, timeout_graceful_shutdown=10), over)
    async with asyncio.TaskGroup() as running:
        running.create_task(server.serve())
        await session.run()
        over.set()
