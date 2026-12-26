import asyncio
import dataclasses
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
import pytest
import websockets

from voicewell.faked_voicewell.web import listens, port_of, serving
from voicewell.played_table import an_order
from voicewell.session import as_shipped, main
from voicewell.session.bubbles.punctuator.fake import FakePunctuator
from voicewell.session.hearing.listener.fake import FakeListener, Said
from voicewell.session.phones.messages import (
    AUDIO_PATH,
    NOT_LET_IN,
    TEXT_PATH,
    Arrived,
    Bubble,
    EndSession,
    LanguageChosen,
    LetIn,
    SessionEnded,
    TappedToRecord,
    ToPhone,
)
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.desk_link import SessionOrder
from voicewell.shared.wire import read_exactly, written
from voicewell.test_session.playing import ROOM, Desk, played


class TestTheProgramOnItsGpu:
    @played
    async def test_it_serves_phones_over_the_web_a_broken_one_failing_alone_and_exits_once_the_session_has_ended(
        self,
    ) -> None:
        desk = Desk()
        async with the_program(desk) as program, asyncio.TaskGroup() as talking:
            address = program.address

            assert await refused_with(address, key="a key of another session") == NOT_LET_IN

            host = await arrived_over_the_web(address, key=program.order.host_key)
            guest = await arrived_over_the_web(address, key=program.order.guest_key)
            first = await tapped_over_the_web(address, audio_key=host.audio_key, recording="host")
            talking.create_task(sends_noise(first))
            broken = await tapped_over_the_web(address, audio_key=guest.audio_key, recording="guest")
            await broken.send(b"odd")
            await asyncio.wait_for(broken.wait_closed(), 10)
            again = await tapped_over_the_web(address, audio_key=host.audio_key, recording="host 2")
            talking.create_task(sends_noise(again))
            await asyncio.wait_for(first.wait_closed(), 10)

            for phone in (host, guest):
                assert await asyncio.wait_for(first_words(phone.text), 30) == ("Shall", "we", "start")

            await host.text.send(written(EndSession()))
            for phone in (host, guest):
                await asyncio.wait_for(until_told(phone.text, SessionEnded), 10)
            await asyncio.wait_for(program.running, 20)

            assert desk.calls[0].ended_ago is None
            assert desk.calls[-1].ended_ago is not None


FAR_OFF = datetime(2100, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Program:
    address: str
    order: SessionOrder
    running: asyncio.Task[None]


@dataclass(frozen=True)
class PhoneOverTheWeb:
    text: websockets.ClientConnection
    audio_key: str


@asynccontextmanager
async def the_program(desk: Desk) -> AsyncGenerator[Program, None]:
    listener = FakeListener([Said("Ann", 5.0, "shall we start", ROOM)], ("the Listener's fake",))
    listening, port = listens(0), await a_free_port()
    order = dataclasses.replace(
        an_order(SteppedClock()),
        front_desk_address=f"http://127.0.0.1:{port_of(listening)}",
        end_by=FAR_OFF,
    )
    async with serving(desk.web, listening), asyncio.TaskGroup() as running:
        session = main.serve(order, as_shipped(), listener, punctuator=FakePunctuator(["Shall we start"]), port=port)
        program = running.create_task(session)
        await desk.called.wait()
        yield Program(f"ws://127.0.0.1:{port}", order, program)


async def a_free_port() -> int:
    async with await asyncio.start_server(lambda *_: None, "127.0.0.1", 0) as server:
        port: int = server.sockets[0].getsockname()[1]
        return port


async def refused_with(address: str, *, key: str) -> int:
    stranger = await websockets.connect(address + TEXT_PATH)
    await stranger.send(written(Arrived(key)))
    with pytest.raises(websockets.ConnectionClosed) as refused:
        await stranger.recv()
    assert refused.value.rcvd is not None
    return refused.value.rcvd.code


async def arrived_over_the_web(address: str, *, key: str) -> PhoneOverTheWeb:
    text = await websockets.connect(address + TEXT_PATH)
    await text.send(written(Arrived(key)))
    let_in = read_exactly(str(await text.recv()), ToPhone)
    assert isinstance(let_in, LetIn)
    await text.send(written(LanguageChosen("eng_Latn")))
    return PhoneOverTheWeb(text, let_in.audio_key)


async def tapped_over_the_web(address: str, *, audio_key: str, recording: str) -> websockets.ClientConnection:
    audio = await websockets.connect(address + AUDIO_PATH)
    await audio.send(written(TappedToRecord(audio_key, 16_000, 0.0, recording)))
    return audio


async def sends_noise(audio: websockets.ClientConnection) -> None:
    noise = np.random.default_rng(0).normal(0, 3000, 1600).astype(np.int16).tobytes()
    try:
        while True:
            await audio.send(noise)
            await asyncio.sleep(0.1)
    except websockets.ConnectionClosed:
        return


async def until_told[Told: ToPhone](text: websockets.ClientConnection, kind: type[Told]) -> Told:
    while True:
        message = read_exactly(str(await text.recv()), ToPhone)
        if isinstance(message, kind):
            return message


async def first_words(text: websockets.ClientConnection) -> tuple[str, ...]:
    while (bubble := await until_told(text, Bubble)).partial or not bubble.voice:
        pass
    return bubble.final
