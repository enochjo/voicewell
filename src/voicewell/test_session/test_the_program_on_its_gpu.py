import asyncio
from array import array
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import numpy as np
import pytest
import websockets

from voicewell.played_phone import Phone, arrives, over_the_web
from voicewell.session import main
from voicewell.session.listener.fake import FakeListener, Said
from voicewell.session.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    Arrived,
    EndSession,
    TappedToRecord,
)
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import SessionOrder
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.shared.serving import listens, port_of, serving
from voicewell.shared.wire import written
from voicewell.test_session.played_table import an_order
from voicewell.test_session.playing import played


class TestTheProgramOnItsGpu:
    @played
    async def test_it_serves_phones_until_the_end_and_a_broken_one_fails_alone(
        self,
    ) -> None:
        front_desk = FakeFrontDesk()
        async with the_program(front_desk) as program:
            address, order = program.address, program.order
            connect = over_the_web(address, {})

            await is_refused(address, path=TEXT_PATH, first=Arrived("a key of another session"))
            tapped = TappedToRecord("an audio key of another session", MIC_RATE, 0.0)
            await is_refused(address, path=AUDIO_PATH, first=tapped)

            async with (
                arrives(connect, key=order.host_key, language="eng_Latn") as host,
                arrives(connect, key=order.guest_key, language="eng_Latn") as guest,
                asyncio.TaskGroup() as talking,
            ):
                begun = asyncio.Event()
                first = talking.create_task(records_until_closed(host, begun))
                await begun.wait()
                await breaks_its_recording(address, audio_key=guest.screen.audio_key)
                talking.create_task(records_until_closed(host, asyncio.Event()))
                await asyncio.wait_for(first, 10)

                for phone in (host, guest):
                    await phone.reads("shall we start")
                    assert phone.captions == ("shall we start",)

                await host.says(EndSession())
                for phone in (host, guest):
                    await phone.sees_it_end()
                await asyncio.wait_for(program.running, 20)

            assert front_desk.heard[0].ended_ago is None
            assert front_desk.heard[-1].ended_ago is not None


MIC_RATE = 16_000


@dataclass(frozen=True)
class Program:
    address: str
    order: SessionOrder
    running: asyncio.Task[None]


@asynccontextmanager
async def the_program(front_desk: FakeFrontDesk) -> AsyncGenerator[Program, None]:
    listener = FakeListener([Said("Ann", 5.0, "shall we start", 0.1)])
    listening, port = listens(0), await a_free_port()
    order = an_order(front_desk_address=f"http://127.0.0.1:{port_of(listening)}")
    async with serving(front_desk.web, listening), asyncio.TaskGroup() as running:
        session = main.serve(order, listener, FakeWriter(SystemClock(), 0), port=port)
        program = running.create_task(session)
        await front_desk.called.wait()
        yield Program(f"http://127.0.0.1:{port}", order, program)


async def a_free_port() -> int:
    async with await asyncio.start_server(lambda *_: None, "127.0.0.1", 0) as server:
        port: int = server.sockets[0].getsockname()[1]
        return port


async def is_refused(address: str, *, path: str, first: Arrived | TappedToRecord) -> None:
    async with websockets.connect(address.replace("http", "ws", 1) + path) as stranger:
        await stranger.send(written(first))
        with pytest.raises(websockets.ConnectionClosed):
            await asyncio.wait_for(stranger.recv(), 10)


async def breaks_its_recording(address: str, *, audio_key: str) -> None:
    async with websockets.connect(address.replace("http", "ws", 1) + AUDIO_PATH) as audio:
        await audio.send(written(TappedToRecord(audio_key, MIC_RATE, 0.0)))
        await audio.send(b"odd")
        await asyncio.wait_for(audio.wait_closed(), 10)


async def records_until_closed(phone: Phone, begun: asyncio.Event) -> None:
    noise = array("h", np.random.default_rng(0).normal(0, 3000, MIC_RATE // 10).astype(np.int16).tobytes())
    try:
        async with phone.records(rate=MIC_RATE, at=0.0) as hears:
            begun.set()
            while True:
                await hears(noise)
                await asyncio.sleep(0.1)
    except websockets.ConnectionClosed:
        return
