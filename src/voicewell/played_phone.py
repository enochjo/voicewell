import asyncio
from array import array
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import timedelta
from typing import Protocol

import websockets

from voicewell.session.ids import AudioKey, TurnId, VoiceNumber
from voicewell.session.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    Arrived,
    Bubble,
    BubbleGone,
    CaughtUp,
    FromPhone,
    HostsCredits,
    LanguageChosen,
    LanguagesChanged,
    LetIn,
    PeopleHere,
    SaidBy,
    SessionEnded,
    TappedToRecord,
    ToPhone,
    VoiceNamed,
    VoicesNotRead,
    sound_sent,
)
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import PageKey
from voicewell.shared.languages import Language
from voicewell.shared.wire import Unreadable, read_exactly, written

__all__ = ["Phone", "Screen", "arrives", "heard_in_real_time", "over_the_web"]

_WITHIN_SECONDS = 30


class Connection(Protocol):
    async def send(self, said: str | bytes, /) -> None: ...

    async def recv(self) -> str | bytes: ...


type Connect = Callable[[str], AbstractAsyncContextManager[Connection]]


class Screen:
    def __init__(self) -> None:
        self._audio_key: AudioKey | None = None
        self.said_by: dict[TurnId, VoiceNumber | None] = {}
        self.names: dict[VoiceNumber, str] = {}
        self.ended = False
        self._bubbles: dict[TurnId, Bubble] = {}

    @property
    def audio_key(self) -> AudioKey:
        assert self._audio_key is not None, "no session has let this Phone in"
        return self._audio_key

    @property
    def bubbles(self) -> tuple[Bubble, ...]:
        return tuple(self._bubbles.values())

    def follow(self, text: str) -> ToPhone:
        message = read_exactly(text, ToPhone)
        assert not isinstance(message, Unreadable), f"a Phone page can't read {text}"
        assert self._audio_key is not None or isinstance(message, LetIn), (
            f"the session told a Phone {text} before letting it in"
        )
        match message:
            case LetIn(audio_key):
                self._audio_key = audio_key
            case Bubble() as bubble:
                self._bubbles[bubble.id] = bubble
            case BubbleGone(bubble_id):
                self._bubbles.pop(bubble_id, None)
            case SaidBy(voice, bubbles):
                self.said_by |= dict.fromkeys(bubbles, voice)
            case VoiceNamed(voice, name):
                self.names[voice] = name
            case SessionEnded():
                self.ended = True
            case CaughtUp() | PeopleHere() | LanguagesChanged() | VoicesNotRead() | HostsCredits():
                pass
        return message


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
async def arrives(connect: Connect, *, key: PageKey, language: Language) -> AsyncGenerator[Phone, None]:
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
        await clock.sleep(timedelta(seconds=len(sound) / rate))


def over_the_web(session_address: str, headers: Mapping[str, str]) -> Connect:
    address = session_address.replace("http", "ws", 1)
    return lambda path: websockets.connect(address + path, additional_headers=headers)
