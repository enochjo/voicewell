import asyncio
from array import array
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Protocol

import websockets

from voicewell.played_phone.screen import Screen
from voicewell.session.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    Arrived,
    FromPhone,
    LanguageChosen,
    TappedToRecord,
    ToPhone,
    sound_sent,
)
from voicewell.shared.clock import Clock
from voicewell.shared.wire import written

__all__ = ["Phone", "Screen", "arrives", "heard_in_real_time", "over_the_web"]

_WITHIN_SECONDS = 30


class Connection(Protocol):
    async def send(self, said: str | bytes, /) -> None: ...

    async def recv(self) -> str | bytes: ...


type Connect = Callable[[str], AbstractAsyncContextManager[Connection]]


class Phone:
    def __init__(self, text: Connection, connect: Connect) -> None:
        self.screen = Screen()
        self._text = text
        self._connect = connect

    @property
    def captions(self) -> tuple[str, ...]:
        return tuple(bubble.caption for bubble in self.screen.bubbles)

    async def says(self, message: FromPhone) -> None:
        await self._text.send(written(message))

    async def is_told(self) -> ToPhone:
        return self.screen.follow(str(await self._text.recv()))

    async def reads(self, words: str) -> None:
        await self._is_told_until(lambda: any(words in caption for caption in self.captions))

    async def sees_it_end(self) -> None:
        await self._is_told_until(lambda: self.screen.ended)

    @asynccontextmanager
    async def records(self, *, rate: int, at: float) -> AsyncGenerator[Callable[[array[int]], Awaitable[None]], None]:
        async with self._connect(AUDIO_PATH) as audio:
            await audio.send(written(TappedToRecord(self.screen.audio_key, rate, at)))
            yield lambda samples: audio.send(sound_sent(samples))

    async def _is_told_until(self, done: Callable[[], bool]) -> None:
        async with asyncio.timeout(_WITHIN_SECONDS):
            while not done():
                await self.is_told()


@asynccontextmanager
async def arrives(connect: Connect, *, key: str, language: str) -> AsyncGenerator[Phone, None]:
    async with connect(TEXT_PATH) as text:
        phone = Phone(text, connect)
        await phone.says(Arrived(key))
        await phone.is_told()
        await phone.says(LanguageChosen(language))
        yield phone


async def heard_in_real_time(
    hears: Callable[[array[int]], Awaitable[None]], sound: array[int], *, rate: int, clock: Clock
) -> None:
    while True:
        await hears(sound)
        await clock.sleep(len(sound) / rate)


def over_the_web(session_address: str, headers: Mapping[str, str]) -> Connect:
    address = session_address.replace("http", "ws", 1)
    return lambda path: websockets.connect(address + path, additional_headers=headers)
