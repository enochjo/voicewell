import asyncio
import dataclasses
import json
import logging
from array import array
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from voicewell.session.hearing.beats import TIMES_HEARD, WINDOW_SECONDS, Beat
from voicewell.session.hearing.build import RATE, SHORTEST_VOICEPRINT
from voicewell.session.hearing.listener import (
    Guesses,
    Heard,
    Listener,
    SpeakerTurn,
    Window,
)
from voicewell.session.hearing.listener.listening import LISTENING_VERSION
from voicewell.session.hearing.timeline import CONVERTING_VERSION, Timeline
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import started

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

SHORTEST_VOICEPRINT_SECONDS = SHORTEST_VOICEPRINT / RATE


@dataclass(frozen=True)
class HeardWith:
    builds: tuple[str, ...]
    settings: Mapping[str, float]

    def kept(self) -> dict[str, object]:
        return {"builds": self.builds, **self.settings}


def heard_with(builds: tuple[str, ...]) -> HeardWith:
    return HeardWith(
        builds,
        {
            "window_seconds": WINDOW_SECONDS,
            "times_heard": TIMES_HEARD,
            "converter": CONVERTING_VERSION,
            "listening": LISTENING_VERSION,
        },
    )


class TimingAnswer(Protocol):
    @property
    def number(self) -> int: ...

    @property
    def at(self) -> float: ...


class Recording(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def rate(self) -> int: ...

    @property
    def at(self) -> float: ...

    def __aiter__(self) -> AsyncIterator[array[int] | TimingAnswer]: ...

    async def check_timing(self, number: int) -> None: ...


@dataclass(frozen=True)
class HeardBeat:
    beat: Beat
    heard: tuple[Heard, ...]


class Hearing:
    def __init__(
        self,
        listener: Listener,
        clock: Clock,
        take: Callable[[HeardBeat], None],
        *,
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
        phone = recording.name
        assert phone not in self._tapped, "every Recording has a name of its own"
        try:
            await self._follow(recording)
        except Exception:
            log.exception("The Recording of %s failed, so it alone has ended", phone)

    async def _follow(self, recording: Recording) -> None:
        phone = recording.name
        self._timeline.tapped(phone, recording.rate, recording.at, at=self._now())
        try:
            await self._take_in(recording)
        finally:
            self._timeline.left(phone, self._now())
            self._handed_in.set()

    async def _take_in(self, recording: Recording) -> None:
        phone = recording.name
        self._tapped.append(phone)
        self._getting_ready.append(phone)
        if self._hearing is None and not self._stopped:
            self._hearing = started(self._hear())
        await self._check_timing(recording)
        async for arrived in recording:
            if isinstance(arrived, array):
                self._timeline.heard(phone, arrived, self._now())
            else:
                self._timeline.answered(phone, arrived.number, arrived.at, at=self._now())
            await self._check_timing(recording)

    async def _check_timing(self, recording: Recording) -> None:
        self._handed_in.set()
        if (number := self._timeline.timing_check(recording.name, self._now())) is not None:
            await recording.check_timing(number)

    def stop(self) -> None:
        self._stopped = True
        if self._hearing is not None:
            self._hearing.cancel()

    async def lost(self) -> None:
        await self._lost.wait()

    async def heard_everything(self) -> None:
        if self._hearing is not None:
            await asyncio.wait([self._hearing])

    def _now(self) -> float:
        return (self._clock.now() - self._started).total_seconds()

    async def _hear(self) -> None:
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
        for phone in [phone for phone in self._getting_ready if timeline.placed(phone)]:
            self._getting_ready.remove(phone)
            self._heard.append(phone)
        while any(timeline.reached(phone, self._last_beat_released.next()) for phone in self._heard):
            beat = self._last_beat_released.next()
            if any(
                timeline.keeps_up(phone, self._now()) and not timeline.reached(phone, beat)
                for phone in self._heard
                if timeline.next_beat(phone) <= beat
            ):
                if self._waiting_since is None:
                    self._waiting_since = self._now()
                break
            self._last_beat_released = beat
        trip = [run for phone in self._heard for run in self._windows_released(phone)]
        trip.sort(key=lambda run: (run[0], self._tapped.index(run[1].phone)))
        heard = await self._hear_trip([window for _, window in trip]) if trip else ()
        for beat in sorted({beat for beat, _ in trip}):
            at_beat = tuple(what for (b, _), what in zip(trip, heard, strict=True) if b == beat)
            self._take(HeardBeat(beat, at_beat))
        for phone in [
            phone
            for phone in self._heard
            if not timeline.sending(phone) and not timeline.reached(phone, timeline.next_beat(phone))
        ]:
            self._heard.remove(phone)
            self._listener.heard_to_the_end(phone)
            self._heard_to_the_end(phone)

    def _windows_released(self, phone: str) -> list[tuple[Beat, Window]]:
        timeline, runs = self._timeline, []
        while (beat := timeline.next_beat(phone)) <= self._last_beat_released and timeline.reached(phone, beat):
            runs.append((beat, timeline.window(phone)))
        return runs

    async def _hear_trip(self, windows: Sequence[Window]) -> tuple[Heard, ...]:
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
            **(dataclasses.asdict(trip.spent) if trip.spent else {}),
        }
        log.info("Shared trip %s", json.dumps(entry))
        return trip.heard
