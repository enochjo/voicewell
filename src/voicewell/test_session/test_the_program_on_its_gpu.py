import asyncio
import dataclasses
from datetime import UTC, datetime

import numpy as np
import pytest
import uvicorn
import websockets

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
from voicewell.shared.wire import read_exactly, written
from voicewell.test_session.test_ending import Desk
from voicewell.test_session.test_speaking import ROOM, played

MEMORY_MB = 1520


class TestTheProgramOnItsGpu:
    @played
    async def test_it_serves_phones_over_the_web_a_broken_one_failing_alone_and_exits_once_the_session_has_ended(
        self,
    ) -> None:
        listener = FakeListener([Said("Ann", 5.0, "shall we start", ROOM)], ("the Listener's fake",))
        desk = Desk()
        async with asyncio.TaskGroup() as running:
            desk_port, port = await a_free_port(), await a_free_port()
            serving = asyncio.Event()

            async def now_serving() -> None:
                serving.set()

            front_desk = uvicorn.Server(
                uvicorn.Config(desk.web, port=desk_port, log_level="warning", callback_notify=now_serving)
            )
            running.create_task(front_desk.serve())
            await serving.wait()
            order = dataclasses.replace(
                an_order(SteppedClock()), front_desk_address=f"http://127.0.0.1:{desk_port}", end_by=FAR_OFF
            )
            punctuator = FakePunctuator(["Shall we start"])
            program = running.create_task(main.serve(order, as_shipped(), listener, punctuator, port))
            await desk.called.wait()

            address = f"ws://127.0.0.1:{port}"
            stranger = await websockets.connect(address + TEXT_PATH)
            await stranger.send(written(Arrived("a key of another session")))
            with pytest.raises(websockets.ConnectionClosed) as refused:
                await stranger.recv()
            assert refused.value.rcvd is not None
            assert refused.value.rcvd.code == NOT_LET_IN

            host, hosts_audio_key = await arrived_over_the_web(address, key=order.host_key)
            guest, guests_audio_key = await arrived_over_the_web(address, key=order.guest_key)
            first = await tapped_over_the_web(address, audio_key=hosts_audio_key, recording="host")
            running.create_task(sends_noise(first))
            broken = await tapped_over_the_web(address, audio_key=guests_audio_key, recording="guest")
            await broken.send(b"odd")
            await asyncio.wait_for(broken.wait_closed(), 10)
            again = await tapped_over_the_web(address, audio_key=hosts_audio_key, recording="host again")
            running.create_task(sends_noise(again))
            await asyncio.wait_for(first.wait_closed(), 10)

            for phone in (host, guest):
                assert await asyncio.wait_for(first_words(phone), 30) == ("Shall", "we", "start")

            await host.send(written(EndSession()))
            for phone in (host, guest):
                await asyncio.wait_for(until_told(phone, SessionEnded), 10)
            await asyncio.wait_for(program, 20)

            assert desk.calls[0].ended_ago is None
            assert desk.calls[-1].ended_ago is not None

            front_desk.should_exit = True


FAR_OFF = datetime(2100, 1, 1, tzinfo=UTC)


async def a_free_port() -> int:
    async with await asyncio.start_server(lambda *_: None, "127.0.0.1", 0) as server:
        port: int = server.sockets[0].getsockname()[1]
        return port


async def arrived_over_the_web(address: str, *, key: str) -> tuple[websockets.ClientConnection, str]:
    text = await websockets.connect(address + TEXT_PATH)
    await text.send(written(Arrived(key)))
    let_in = read_exactly(str(await text.recv()), ToPhone)
    assert isinstance(let_in, LetIn)
    await text.send(written(LanguageChosen("eng_Latn")))
    return text, let_in.audio_key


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
