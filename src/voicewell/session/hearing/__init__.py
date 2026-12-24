"""Hearing: every Phone's Recording laid on the session's clock and heard by the Listener at the beats of the Hearing
grid, every placed Phone together in Shared trips, with what was heard handed on."""

import asyncio
import json
import logging
from array import array
from collections.abc import AsyncIterator, Callable
from dataclasses import asdict, dataclass
from typing import Protocol

from voicewell.session.hearing.build import RATE, SHORTEST_VOICEPRINT
from voicewell.session.hearing.listener import (
    Guesses,
    Heard,
    Listener,
    SpeakerTurn,
    Window,
)
from voicewell.session.hearing.listener.listening import LISTENING_VERSION
from voicewell.session.hearing.timeline import CONVERTING_VERSION, TIMES_HEARD, WINDOW_SECONDS, Beat, Timeline
from voicewell.shared.clock import Clock

__all__ = [
    "SHORTEST_VOICEPRINT_SECONDS",
    "Beat",
    "Guesses",
    "Heard",
    "HeardBeat",
    "HeardWith",
    "Hearing",
    "Listener",
    "SpeakerTurn",
    "heard_with",
]

log = logging.getLogger(__name__)

# A voiceprint never holds less speech than this, in seconds.
SHORTEST_VOICEPRINT_SECONDS = SHORTEST_VOICEPRINT / RATE


@dataclass(frozen=True)
class HeardWith:
    """Everything besides a Phone's audio that changes what a Listener answers for it: each model's build, the Grid run's
    window in seconds, Times heard, the converter's version and Listening's. Stored model outputs are filed by it, its
    fields' names too, so those heard with any other are stale."""

    builds: tuple[str, ...]
    window_seconds: float
    times_heard: int
    converter: int
    listening: int


def heard_with(builds: tuple[str, ...]) -> HeardWith:
    """What a session hears with through a Listener whose models are at `builds`, as its `builds` gives them."""
    return HeardWith(builds, WINDOW_SECONDS, TIMES_HEARD, CONVERTING_VERSION, LISTENING_VERSION)


class TimingAnswer(Protocol):
    """A Phone's answer to the timing check numbered `number`: what its own clock read then, `at`, in seconds."""

    @property
    def number(self) -> int: ...

    @property
    def at(self) -> float: ...


class Recording(Protocol):
    """One Phone's Recording as it arrives, which starts now and ends when nothing more does: under a `name` no other in the
    session has, `rate` samples a second, its Phone's own clock reading `at`, in seconds, at the first."""

    @property
    def name(self) -> str: ...

    @property
    def rate(self) -> int: ...

    @property
    def at(self) -> float: ...

    def __aiter__(self) -> AsyncIterator[array[int] | TimingAnswer]:
        """Each stretch of its sound, in whole 16-bit samples, and each answer to a timing check, in the order they arrive."""
        ...

    async def check_timing(self, number: int) -> None:
        """Asks its Phone what its own clock reads, by a timing check numbered `number`."""
        ...


@dataclass(frozen=True)
class HeardBeat:
    """What the Listener heard of some placed Phones at `beat`: every one that keeps up, unless `beat` is one before the last
    handed on, when it was heard late, of a Phone just placed or one that didn't keep up."""

    beat: Beat
    heard: tuple[Heard, ...]


class Hearing:
    """Hears every Phone's Recording through `listener` from its tap to record, on beats counted from when this is made.
    `take` is handed what was heard at each beat, each Phone's in order, one heard late there after the others; then
    `heard_to_the_end` is told, by its name, that nothing more of a Phone will be. If hearing fails, the session is lost."""

    def __init__(
        self,
        listener: Listener,
        clock: Clock,
        take: Callable[[HeardBeat], None],
        heard_to_the_end: Callable[[str], None],
    ) -> None:
        self._listener = listener
        self._clock = clock
        self._take = take
        self._heard_to_the_end = heard_to_the_end
        self._started = clock.now()
        self._timeline = Timeline()
        self._tapped: list[str] = []
        self._getting_ready: list[str] = []
        self._heard: list[str] = []
        self._last_beat_released = Beat(0)
        self._waiting_since: float | None = None
        self._hearing: asyncio.Task[None] | None = None
        self._stopped = False
        self._handed_in = asyncio.Event()
        self._lost = asyncio.Event()

    async def record(self, recording: Recording) -> None:
        """Hears `recording`, which starts now, until it ends. If taking it fails, it alone ends there, as if its
        Phone had left, and one App log entry says why."""
        phone = recording.name
        assert phone not in self._tapped, "every Recording has a name of its own"
        try:
            self._timeline.tapped(phone, recording.rate, recording.at, self._now())
            try:
                await self._take_in(recording)
            finally:
                self._timeline.left(phone, self._now())
                self._handed_in.set()
        except Exception:
            log.exception("The Recording of %s failed, so it alone has ended", phone)

    async def _take_in(self, recording: Recording) -> None:
        phone = recording.name
        self._tapped.append(phone)
        self._getting_ready.append(phone)
        if self._hearing is None and not self._stopped:
            self._hearing = asyncio.create_task(self._hear())
        await self._check_timing(recording)
        async for arrived in recording:
            if isinstance(arrived, array):
                self._timeline.heard(phone, arrived, self._now())
            else:
                self._timeline.answered(phone, arrived.number, arrived.at, self._now())
            await self._check_timing(recording)

    async def _check_timing(self, recording: Recording) -> None:
        self._handed_in.set()
        if (number := self._timeline.timing_check(recording.name, self._now())) is not None:
            await recording.check_timing(number)

    def stop(self) -> None:
        """Hears nothing more, of any Recording."""
        self._stopped = True
        if self._hearing is not None:
            self._hearing.cancel()

    async def lost(self) -> None:
        """Returns once hearing has failed and the session is lost; never otherwise."""
        await self._lost.wait()

    async def heard_everything(self) -> None:
        """Returns once every Recording has ended and been heard to the end, or hearing has failed or stopped. Called once
        every Recording so far has ended."""
        if self._hearing is not None:
            await asyncio.wait([self._hearing])

    def _now(self) -> float:
        return (self._clock.now() - self._started).total_seconds()

    async def _hear(self) -> None:
        """Hears every ready beat until no Phone records or is still to be heard; a failure loses the session."""
        # One that leaves is placed as it does, if it wasn't, so none stays in _getting_ready.
        try:
            while self._getting_ready or self._heard:
                await self._handed_in.wait()
                self._handed_in.clear()
                await self._hear_ready_beats()
        except Exception:
            log.exception("Hearing failed, so the session is lost")
            self._lost.set()
            return
        self._hearing = None

    async def _hear_ready_beats(self) -> None:
        timeline = self._timeline
        for phone in [phone for phone in self._getting_ready if timeline.next_beat(phone) is not None]:
            self._getting_ready.remove(phone)
            self._heard.append(phone)
        while any(timeline.reached(phone, self._last_beat_released.next()) for phone in self._heard):
            beat = self._last_beat_released.next()
            if any(
                timeline.keeps_up(phone, self._now()) and not timeline.reached(phone, beat)
                for phone in self._heard
                if self._next_beat(phone) <= beat
            ):
                if self._waiting_since is None:
                    self._waiting_since = self._now()
                break
            self._last_beat_released = beat
        trip = [run for phone in self._heard for run in self._windows_released(phone)]
        trip.sort(key=lambda run: (run[0], self._tapped.index(run[1].phone)))
        heard = await self._hear_trip([window for _, window in trip]) if trip else []
        for beat in sorted({beat for beat, _ in trip}):
            at_beat = tuple(what for (b, _), what in zip(trip, heard, strict=True) if b == beat)
            self._take(HeardBeat(beat, at_beat))
        for phone in [
            phone
            for phone in self._heard
            if not timeline.sending(phone) and not timeline.reached(phone, self._next_beat(phone))
        ]:
            self._heard.remove(phone)
            self._heard_to_the_end(phone)

    def _next_beat(self, phone: str) -> Beat:
        beat = self._timeline.next_beat(phone)
        assert beat is not None, "a Phone being heard is placed"
        return beat

    def _windows_released(self, phone: str) -> list[tuple[Beat, Window]]:
        """The Phone's Grid runs at every beat it has reached up to the last beat released, each with its beat."""
        runs = []
        while (beat := self._next_beat(phone)) <= self._last_beat_released and self._timeline.reached(phone, beat):
            runs.append((beat, self._timeline.window(phone)))
        return runs

    async def _hear_trip(self, windows: list[Window]) -> list[Heard]:
        """What the Listener heard in `windows`, one Shared trip, with an App log entry of where its time went."""
        now = self._now()
        waited, self._waiting_since = now - (self._waiting_since or now), None
        behind = {
            phone: now - self._timeline.heard_until(phone) for phone in self._heard if self._timeline.sending(phone)
        }
        trip = await self._listener.hear(windows)
        entry = {
            "beats": sorted({Beat(window.beat).at for window in windows}),
            "windows": len(windows),
            "waited": round(waited, 3),
            "behind": {phone: round(seconds, 3) for phone, seconds in behind.items()},
            **(asdict(trip.spent) if trip.spent else {}),
        }
        log.info("Shared trip %s", json.dumps(entry))
        return trip.heard
