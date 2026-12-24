"""A Phone played by code: how its mic, clock and network behave, and all a person does on it."""

import asyncio
import math
from array import array
from collections.abc import Callable, Coroutine, Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
from starlette.types import ASGIApp

from voicewell.played_table.connection import Connection
from voicewell.session.phones.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    Arrived,
    Bubble,
    BubbleGone,
    Corrected,
    EndSession,
    FromPhone,
    LanguageChosen,
    LetIn,
    NameVoice,
    TappedToRecord,
    TimingCheckAnswered,
    ToPhone,
    ToRecorder,
    VoiceNamed,
    sound_sent,
)
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.wire import read_exactly, written

# How often a Phone sends what it has heard since it last sent, in seconds, as the Phone page does.
SENDS_EVERY_SECONDS = 0.1

# What a mic hears, given the number of a sample, 0 at its tap, and the moment it hears that one and each after, in seconds on
# the session's clock: those samples, whole numbers at a full scale of 32768; fewer, or none, once it has heard all it will.
type Mic = Callable[[int, np.ndarray], np.ndarray]


@dataclass(frozen=True)
class SimulatedPhone:
    """How one Phone's mic, clock and network behave. Phones alike behave alike each time they are played."""

    # Samples a second it hears, on its own clock.
    rate: int = 48_000
    # Its own clock reads `clock_offset + t * (1 + drift_ppm / 1e6)` at the session's moment `t`.
    clock_offset: float = 0.0
    drift_ppm: float = 0.0
    # How much later, in seconds of its own clock, it stamps its tap, as a page that learns of its audio late does.
    stamps_late_by: float = 0.0
    # It answers each timing check after a round trip drawn evenly from these seconds, at a moment drawn evenly within.
    round_trips: tuple[float, float] = (0.0, 0.0)
    seed: int = 0

    def own_clock(self, at: float) -> float:
        """What its own clock reads at the session's moment `at`."""
        return self.clock_offset + at * (1 + self.drift_ppm / 1e6)

    def heard_by(self, at: float, tapped_at: float) -> int:
        """How many samples it has heard whole by the session's moment `at` since its tap, when its own clock read
        `tapped_at`; negative before it."""
        return math.floor((self.own_clock(at) - tapped_at) * self.rate)

    def moments_of(self, samples: np.ndarray, tapped_at: float) -> np.ndarray:
        """The session's moment it hears each of `samples`, numbered from 0 at that tap."""
        return (tapped_at + samples / self.rate - self.clock_offset) / (1 + self.drift_ppm / 1e6)


@dataclass(frozen=True)
class Received:
    """What a Phone was told, `message`, and `at`, in seconds on the session's clock from its start."""

    at: float
    message: ToPhone


@dataclass(frozen=True)
class Screen:
    """What a Phone shows: its Bubbles, in the order first shown, and each Voice's name, by its number."""

    bubbles: tuple[Bubble, ...]
    names: Mapping[int, str]


class NotLetIn(Exception):
    """The session closed the connection of a Phone it doesn't let in."""


class Phone:
    """A Phone in a played session, under a `name` no other has had: what its person does, each done once the session has dealt
    with it, and all it is told, `received`, each as it arrives. As the page does, it leaves once the session closes either of
    its connections."""

    def __init__(
        self,
        name: str,
        simulated: SimulatedPhone,
        web: ASGIApp,
        clock: SteppedClock,
        now: Callable[[], float],
        start: Callable[[Coroutine[Any, Any, None]], "asyncio.Task[None]"],
    ) -> None:
        self.name = name
        self.received: list[Received] = []
        self.left = False
        self._simulated = simulated
        self._web = web
        self._clock = clock
        self._now = now
        self._start = start
        self._random = np.random.default_rng(simulated.seed)
        self._text = Connection(web, TEXT_PATH, start)
        self._audio: Connection | None = None
        self._opened = [self._text]
        # The tasks that act for it, until it leaves or its Recording ends.
        start(self._read())
        self._recording: list[asyncio.Task[None]] = []

    async def arrive(self, key: str) -> None:
        """Arrives with `key`, before anything else it does. Raises NotLetIn when the session doesn't let it in."""
        await self._say(Arrived(key))
        if self.left:
            raise NotLetIn

    async def choose(self, language: str) -> None:
        """Its reader chooses `language` as My language, so reads in it and speaks it."""
        await self._say(LanguageChosen(language))

    async def name_voice(self, voice: int, name: str) -> None:
        """Its person gives the Voice numbered `voice` the Voice name `name`."""
        await self._say(NameVoice(voice, name))

    async def end_session(self) -> None:
        """Its person confirms that the session ends for everyone."""
        await self._say(EndSession())

    async def tap(self, hears: Mic, tapped_at: float | None = None, recording: str | None = None) -> None:
        """Its person taps to record what `hears` hears, now, or once its own clock reads `tapped_at`, in a Recording named
        `recording`, or as the Phone. Its Recording before, if one is still on, falls silent, its end unknown to the session."""
        self._fall_silent()
        started = self._simulated.own_clock(self._now()) if tapped_at is None else tapped_at
        self._recording = [self._start(self._record(hears, started, recording or self.name))]
        await self._clock.run_on(0)

    async def stop_recording(self) -> None:
        """Its Recording ends."""
        self._fall_silent()
        if self._audio is not None:
            self._audio.close()
        await self._clock.run_on(0)

    async def leave(self) -> None:
        """It goes away."""
        self._let_go()
        await self._clock.run_on(0)

    async def lose_signal(self) -> None:
        """From now on nothing reaches it or comes from it on the connections it has, though it records on, and neither end
        knows. One it opens after works, as when a phone moves from Wi-Fi to mobile data."""
        for connection in (self._text, self._audio):
            if connection is not None:
                connection.lose_signal()
        await self._clock.run_on(0)

    async def regain_signal(self) -> None:
        """All that waited for its signal, both ways, arrives at once."""
        for connection in self._opened:
            connection.regain_signal()
        await self._clock.run_on(0)

    @property
    def screen(self) -> Screen:
        """What it shows now."""
        bubbles: dict[int, Bubble] = {}
        names: dict[int, str] = {}
        for received in self.received:
            match received.message:
                case Bubble() as bubble:
                    bubbles[bubble.id] = bubble
                case BubbleGone(id):
                    del bubbles[id]
                case Corrected(changed, gone):
                    bubbles |= {bubble.id: bubble for bubble in changed}
                    for id in gone:
                        # It may be one this Phone was never sent.
                        bubbles.pop(id, None)
                case VoiceNamed(voice, name):
                    names[voice] = name
                case _:
                    pass
        return Screen(tuple(bubbles.values()), names)

    async def _say(self, message: FromPhone) -> None:
        self._text.send(written(message))
        await self._clock.run_on(0)

    async def _read(self) -> None:
        async for text in self._text:
            message = read_exactly(text, ToPhone)
            assert message is not None, f"a Phone page can't read {text}"
            self.received.append(Received(self._now(), message))
        self._let_go()

    async def _record(self, hears: Mic, tapped_at: float, recording: str) -> None:
        """Taps, and sends all heard since it last sent, at each tenth of a second of the session's clock."""
        simulated, sent = self._simulated, 0
        connection: Connection | None = None
        turn = math.ceil(round(self._now() / SENDS_EVERY_SECONDS, 6))
        while True:
            at = turn * SENDS_EVERY_SECONDS
            await self._clock.sleep(at - self._now())
            heard = simulated.heard_by(at, tapped_at)
            if heard >= 0 and connection is None:
                self._audio = connection = Connection(self._web, AUDIO_PATH, self._start)
                self._opened.append(connection)
                self._recording.append(self._start(self._answer_timing_checks(connection)))
                stamped = tapped_at + simulated.stamps_late_by
                connection.send(written(TappedToRecord(self._audio_key, simulated.rate, stamped, recording)))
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
            read = self._simulated.own_clock(self._now() + float(self._random.uniform(0, round_trip)))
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
