import math
from array import array
from collections.abc import Callable, Coroutine, Mapping, MutableMapping
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import numpy.typing as npt
from starlette.types import ASGIApp

from voicewell.played_table.connection import Connection
from voicewell.session.phones.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    Arrived,
    Bubble,
    BubbleGone,
    Corrected,
    FromPhone,
    HostsCredits,
    LanguageChosen,
    LetIn,
    SessionEnded,
    SessionLanguages,
    TappedToRecord,
    TimingCheckAnswered,
    ToPhone,
    ToRecorder,
    VoiceNamed,
    VoicesNotRead,
    sound_sent,
)
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.wire import read_exactly, written

_SENDS_EVERY_SECONDS = 0.1

type Mic = Callable[[int, npt.NDArray[np.float64]], npt.NDArray[np.int16]]


@dataclass(frozen=True)
class SimulatedPhone:
    rate: int
    clock_offset: float
    drift_ppm: float
    round_trips: tuple[float, float]
    seed: int

    def own_clock(self, at: float) -> float:
        return self.clock_offset + at * (1 + self.drift_ppm / 1e6)

    def heard_by(self, at: float, *, tapped_at: float) -> int:
        return math.floor((self.own_clock(at) - tapped_at) * self.rate)

    def moments_of(self, samples: npt.NDArray[np.int64], tapped_at: float) -> npt.NDArray[np.float64]:
        return (tapped_at + samples / self.rate - self.clock_offset) / (1 + self.drift_ppm / 1e6)


MIC_RATE = 48_000
IN_STEP = SimulatedPhone(MIC_RATE, clock_offset=0.0, drift_ppm=0.0, round_trips=(0.0, 0.0), seed=0)


@dataclass(frozen=True)
class Received:
    at: float
    message: ToPhone


@dataclass(frozen=True)
class Screen:
    bubbles: tuple[Bubble, ...]
    names: Mapping[int, str]


class NotLetIn(Exception):
    pass


class _Started(Protocol):
    def cancel(self) -> bool: ...


def follow_bubbles(bubbles: MutableMapping[int, Bubble], message: ToPhone) -> None:
    match message:
        case Bubble() as bubble:
            bubbles[bubble.id] = bubble
        case BubbleGone(bubble_id):
            del bubbles[bubble_id]
        case Corrected(changed, gone):
            bubbles.update({bubble.id: bubble for bubble in changed})
            for bubble_id in gone:
                bubbles.pop(bubble_id, None)
        case LetIn() | VoiceNamed() | SessionLanguages() | VoicesNotRead() | HostsCredits() | SessionEnded():
            pass


class Phone:
    def __init__(
        self,
        name: str,
        simulated: SimulatedPhone,
        web: ASGIApp,
        *,
        clock: SteppedClock,
        start: Callable[[Coroutine[object, object, None]], _Started],
    ) -> None:
        self.name = name
        self.received: list[Received] = []
        self.left = False
        self._simulated = simulated
        self._web = web
        self._clock = clock
        self._start = start
        self._random = np.random.default_rng(simulated.seed)
        self._text = Connection(web, TEXT_PATH, start)
        self._audio: Connection | None = None
        self._opened = [self._text]
        start(self._read())
        self._recording: list[_Started] = []
        self._taps = 0

    async def arrive(self, key: str) -> None:
        await self.say(Arrived(key))
        if self.left:
            raise NotLetIn

    async def choose(self, language: str) -> None:
        await self.say(LanguageChosen(language))

    @property
    def now(self) -> float:
        return self._simulated.own_clock(self._clock.elapsed())

    async def tap(self, hears: Mic, tapped_at: float) -> None:
        self._fall_silent()
        self._taps += 1
        recording = self.name if self._taps == 1 else f"{self.name} {self._taps}"
        self._recording = [self._start(self._record(hears, tapped_at, recording))]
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

    @property
    def screen(self) -> Screen:
        bubbles: dict[int, Bubble] = {}
        names: dict[int, str] = {}
        for received in self.received:
            follow_bubbles(bubbles, received.message)
            if isinstance(received.message, VoiceNamed):
                names[received.message.voice] = received.message.name
        return Screen(tuple(bubbles.values()), names)

    async def say(self, message: FromPhone) -> None:
        self._text.send(written(message))
        await self._clock.run_on(0)

    async def _read(self) -> None:
        async for text in self._text:
            message = read_exactly(text, ToPhone)
            assert message is not None, f"a Phone page can't read {text}"
            self.received.append(Received(self._clock.elapsed(), message))
        self._let_go()

    async def _record(self, hears: Mic, tapped_at: float, recording: str) -> None:
        simulated, sent = self._simulated, 0
        connection: Connection | None = None
        turn = math.ceil(round(self._clock.elapsed() / _SENDS_EVERY_SECONDS, 6))
        while True:
            at = turn * _SENDS_EVERY_SECONDS
            await self._clock.sleep(at - self._clock.elapsed())
            heard = simulated.heard_by(at, tapped_at=tapped_at)
            if heard >= 0 and connection is None:
                self._audio = connection = Connection(self._web, AUDIO_PATH, self._start)
                self._opened.append(connection)
                self._recording.append(self._start(self._answer_timing_checks(connection)))
                connection.send(written(TappedToRecord(self._audio_key, simulated.rate, tapped_at, recording)))
            if heard > sent and connection is not None:
                moments = simulated.moments_of(np.arange(sent, heard), tapped_at)
                samples = np.asarray(hears(sent, moments), dtype=np.int16)
                if len(samples):
                    connection.send(sound_sent(array("h", samples.tobytes())))
                sent = heard
            turn += 1

    async def _answer_timing_checks(self, connection: Connection) -> None:
        async def answer(number: int) -> None:
            round_trip = float(self._random.uniform(*self._simulated.round_trips))
            read = self._simulated.own_clock(self._clock.elapsed() + float(self._random.uniform(0, round_trip)))
            await self._clock.sleep(round_trip)
            connection.send(written(TimingCheckAnswered(number, read)))

        async for text in connection:
            check = read_exactly(text, ToRecorder)
            assert check is not None, f"a Phone page can't read {text}"
            self._recording.append(self._start(answer(check.number)))
        self._let_go()

    @property
    def _audio_key(self) -> str:
        first = self.received[0].message
        assert isinstance(first, LetIn), f"the session told a Phone {first} before letting it in"
        return first.audio_key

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
