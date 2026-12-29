import math
from array import array
from collections.abc import Callable, Coroutine
from typing import Protocol

import numpy as np
import numpy.typing as npt
from starlette.types import ASGIApp

from voicewell.played_phone.screen import Screen
from voicewell.session.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    FromPhone,
    LanguageChosen,
    TappedToRecord,
    ToPhone,
    sound_sent,
)
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.wire import written
from voicewell.test_session.played_table.connection import Connection

_RATE = 48_000
_SENDS_EVERY_SECONDS = 0.1

type Mic = Callable[[npt.NDArray[np.float64]], npt.NDArray[np.int16]]


class _Started(Protocol):
    def cancel(self) -> bool: ...


class Phone:
    def __init__(
        self,
        web: ASGIApp,
        *,
        clock: SteppedClock,
        clock_offset: float,
        start: Callable[[Coroutine[object, object, None]], _Started],
    ) -> None:
        self.screen = Screen()
        self.received: list[ToPhone] = []
        self.left = False
        self._web = web
        self._clock = clock
        self._clock_offset = clock_offset
        self._start = start
        self._text = Connection(web, TEXT_PATH, start)
        self._audio: Connection | None = None
        self._opened = [self._text]
        start(self._read())
        self._recording: list[_Started] = []

    async def choose(self, language: str) -> None:
        await self.say(LanguageChosen(language))

    async def tap(self, hears: Mic) -> None:
        self._fall_silent()
        self._recording = [self._start(self._record(hears))]
        await self._clock.run_on(0)

    async def stop_recording(self) -> None:
        self._fall_silent()
        if self._audio is not None:
            self._audio.close()
        await self._clock.run_on(0)

    async def leave(self) -> None:
        self._let_go()
        await self._clock.run_on(0)

    async def lose_signal(self) -> None:
        for connection in (self._text, self._audio):
            if connection is not None:
                connection.lose_signal()
        await self._clock.run_on(0)

    async def regain_signal(self) -> None:
        for connection in self._opened:
            connection.regain_signal()
        await self._clock.run_on(0)

    async def say(self, message: FromPhone) -> None:
        self._text.send(written(message))
        await self._clock.run_on(0)

    async def _read(self) -> None:
        async for text in self._text:
            self.received.append(self.screen.follow(text))
        self._let_go()

    async def _record(self, hears: Mic) -> None:
        sent = 0
        tapped_at = self._clock_offset + self._clock.elapsed()
        connection: Connection | None = None
        turn = math.ceil(round(self._clock.elapsed() / _SENDS_EVERY_SECONDS, 6))
        while True:
            at = turn * _SENDS_EVERY_SECONDS
            await self._clock.sleep(at - self._clock.elapsed())
            heard = math.floor((self._clock_offset + at - tapped_at) * _RATE)
            if heard >= 0 and connection is None:
                self._audio = connection = Connection(self._web, AUDIO_PATH, self._start)
                self._opened.append(connection)
                self._recording.append(self._start(self._let_go_once_closed(connection)))
                connection.send(written(TappedToRecord(self.screen.audio_key, _RATE, tapped_at)))
            if heard > sent and connection is not None:
                moments = tapped_at + np.arange(sent, heard) / _RATE - self._clock_offset
                connection.send(sound_sent(array("h", hears(moments).tobytes())))
                sent = heard
            turn += 1

    async def _let_go_once_closed(self, connection: Connection) -> None:
        async for _ in connection:
            pass
        self._let_go()

    def _fall_silent(self) -> None:
        for task in self._recording:
            task.cancel()
        self._recording = []

    def _let_go(self) -> None:
        self.left = True
        self._fall_silent()
        if self._audio is not None:
            self._audio.close()
        self._text.close()
