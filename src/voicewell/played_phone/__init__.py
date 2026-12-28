import asyncio
from array import array
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager

import websockets

from voicewell.played_phone.screen import Screen
from voicewell.session.phones.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    Arrived,
    FromPhone,
    LanguageChosen,
    TappedToRecord,
    sound_sent,
)
from voicewell.shared.wire import written

__all__ = ["Phone", "arrives"]

_WITHIN_SECONDS = 30


class Phone:
    def __init__(self, text: websockets.ClientConnection, audio: Callable[[], websockets.connect]) -> None:
        self.screen = Screen()
        self._text = text
        self._audio = audio

    @property
    def captions(self) -> tuple[str, ...]:
        return tuple(bubble.caption for bubble in self.screen.bubbles)

    async def says(self, message: FromPhone) -> None:
        await self._text.send(written(message))

    async def is_told(self) -> None:
        self.screen.follow(str(await self._text.recv()))

    async def reads(self, words: str) -> None:
        await self._is_told_until(lambda: any(words in caption for caption in self.captions))

    async def sees_it_end(self) -> None:
        await self._is_told_until(lambda: self.screen.ended)

    @asynccontextmanager
    async def records(self, *, rate: int, at: float) -> AsyncGenerator[Callable[[array[int]], Awaitable[None]], None]:
        async with self._audio() as audio:
            await audio.send(written(TappedToRecord(self.screen.audio_key, rate, at)))
            yield lambda samples: audio.send(sound_sent(samples))

    async def _is_told_until(self, done: Callable[[], bool]) -> None:
        async with asyncio.timeout(_WITHIN_SECONDS):
            while not done():
                await self.is_told()


@asynccontextmanager
async def arrives(
    session_address: str, *, key: str, language: str, headers: Mapping[str, str]
) -> AsyncGenerator[Phone, None]:
    address = session_address.replace("http", "ws", 1)
    async with websockets.connect(address + TEXT_PATH, additional_headers=headers) as text:
        phone = Phone(text, lambda: websockets.connect(address + AUDIO_PATH, additional_headers=headers))
        await phone.says(Arrived(key))
        await phone.is_told()
        await phone.says(LanguageChosen(language))
        yield phone
