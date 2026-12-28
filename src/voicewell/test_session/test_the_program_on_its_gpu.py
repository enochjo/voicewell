import asyncio
import dataclasses
from array import array
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
import pytest
import websockets

from voicewell.played_phone import Phone, arrives
from voicewell.session import main
from voicewell.session.hearing.listener.fake import FakeListener, Said
from voicewell.session.phones.captions.writer.fake import FakeWriter
from voicewell.session.phones.messages import (
    AUDIO_PATH,
    NOT_LET_IN,
    TEXT_PATH,
    Arrived,
    EndSession,
    TappedToRecord,
)
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link import SessionOrder
from voicewell.shared.serving import listens, port_of, serving
from voicewell.shared.wire import written
from voicewell.test_session.desk import Desk
from voicewell.test_session.played_table import an_order
from voicewell.test_session.playing import played


class TestTheProgramOnItsGpu:
    @played
    async def test_it_serves_phones_over_the_web_a_broken_one_failing_alone_and_exits_once_the_session_has_ended(
        self,
    ) -> None:
        desk = Desk()
        async with the_program(desk) as program:
            address, order = program.address, program.order

            assert await refused_with(address, key="a key of another session") == NOT_LET_IN

            async with (
                arrives(address, key=order.host_key, language="eng_Latn", headers={}) as host,
                arrives(address, key=order.guest_key, language="eng_Latn", headers={}) as guest,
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

            assert desk.calls[0].ended_ago is None
            assert desk.calls[-1].ended_ago is not None


MIC_RATE = 16_000
FAR_OFF = datetime(2100, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Program:
    address: str
    order: SessionOrder
    running: asyncio.Task[None]


@asynccontextmanager
async def the_program(desk: Desk) -> AsyncGenerator[Program, None]:
    listener = FakeListener([Said("Ann", 5.0, "shall we start", 0.1)])
    listening, port = listens(0), await a_free_port()
    order = dataclasses.replace(
        an_order(SteppedClock()),
        front_desk_address=f"http://127.0.0.1:{port_of(listening)}",
        end_by=FAR_OFF,
    )
    async with serving(desk.web, listening), asyncio.TaskGroup() as running:
        session = main.serve(order, listener, FakeWriter(SteppedClock(), 0), port=port)
        program = running.create_task(session)
        await desk.called.wait()
        yield Program(f"http://127.0.0.1:{port}", order, program)


async def a_free_port() -> int:
    async with await asyncio.start_server(lambda *_: None, "127.0.0.1", 0) as server:
        port: int = server.sockets[0].getsockname()[1]
        return port


async def refused_with(address: str, *, key: str) -> int:
    async with websockets.connect(address.replace("http", "ws", 1) + TEXT_PATH) as stranger:
        await stranger.send(written(Arrived(key)))
        with pytest.raises(websockets.ConnectionClosed) as refused:
            await stranger.recv()
    assert refused.value.rcvd is not None
    return refused.value.rcvd.code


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
