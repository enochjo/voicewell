import asyncio
import itertools
import math
from array import array
from collections.abc import AsyncGenerator, Callable, Coroutine
from contextlib import asynccontextmanager
from datetime import timedelta

import numpy as np
import numpy.typing as npt
from starlette.types import ASGIApp

from voicewell.played_phone import Phone, Screen, arrives
from voicewell.session.messages import FromPhone, LanguageChosen, ToPhone
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link import GuestKey, HostKey
from voicewell.shared.languages import Language
from voicewell.test_session.played_table.connection import Connection

_RATE = 48_000
_SENDS_EVERY_SECONDS = 0.1

type Mic = Callable[[npt.NDArray[np.float64]], npt.NDArray[np.int16]]
type Start = Callable[[Coroutine[object, object, None]], asyncio.Task[None]]


class HeldPhone:
    def __init__(self, web: ASGIApp, *, clock: SteppedClock, clock_offset: float, start: Start) -> None:
        self.received: list[ToPhone] = []
        self._web = web
        self._clock = clock
        self._clock_offset = clock_offset
        self._start = start
        self._opened: list[Connection] = []
        self._recordings: list[asyncio.Task[None]] = []
        self._let_in: asyncio.Future[Phone] = asyncio.get_running_loop().create_future()

    @property
    def screen(self) -> Screen:
        return self._let_in.result().screen

    async def arrive(self, *, key: HostKey | GuestKey, language: Language) -> None:
        self._here = self._start(self._stay(key=key, language=language))
        await self._clock.run_on(0)

    async def say(self, message: FromPhone) -> None:
        await self._let_in.result().says(message)
        await self._clock.run_on(0)

    async def choose(self, language: Language) -> None:
        await self.say(LanguageChosen(language))

    async def tap(self, hears: Mic) -> None:
        for audio in self._opened[1:]:
            audio.signal.clear()
        self._fall_silent()
        self._recordings.append(self._start(self._record(hears)))
        await self._clock.run_on(0)

    async def stop_recording(self) -> None:
        self._fall_silent()
        await self._clock.run_on(0)

    async def leave(self) -> None:
        self._fall_silent()
        self._here.cancel()
        await self._clock.run_on(0)

    async def lose_signal(self) -> None:
        for connection in self._opened:
            connection.signal.clear()
        await self._clock.run_on(0)

    async def regain_signal(self) -> None:
        for connection in self._opened:
            connection.signal.set()
        await self._clock.run_on(0)

    async def _stay(self, *, key: HostKey | GuestKey, language: Language) -> None:
        async with arrives(self._connect, key=key, language=language) as phone:
            self._let_in.set_result(phone)
            while True:
                self.received.append(await phone.is_told())

    async def _record(self, hears: Mic) -> None:
        tapped_at, sent = self._clock.elapsed(), 0
        async with self._let_in.result().records(rate=_RATE, at=self._clock_offset + tapped_at) as send:
            for turn in itertools.count(math.floor(round(tapped_at / _SENDS_EVERY_SECONDS, 6)) + 1):
                at = turn * _SENDS_EVERY_SECONDS
                await self._clock.sleep(timedelta(seconds=at - self._clock.elapsed()))
                heard = math.floor((at - tapped_at) * _RATE)
                await send(array("h", hears(tapped_at + np.arange(sent, heard) / _RATE).tobytes()))
                sent = heard

    @asynccontextmanager
    async def _connect(self, path: str) -> AsyncGenerator[Connection, None]:
        connection = Connection(self._web, path, self._start)
        self._opened.append(connection)
        try:
            yield connection
        finally:
            connection.close()

    def _fall_silent(self) -> None:
        for recording in self._recordings:
            recording.cancel()
