import asyncio
from array import array
from collections.abc import AsyncIterator, Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from voicewell.session.hearing.recordings import Ended, Recordings, StillTalking, TurnGone
from voicewell.session.listener import DiarizerStep, Heard, HeardLive, Listener, RecordingId
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import first_done, started

__all__ = ["Hearing", "LiveTurn", "SettledTurn", "TurnGone"]


class ArrivingSound(Protocol):
    @property
    def id(self) -> RecordingId: ...

    @property
    def rate(self) -> int: ...

    def __aiter__(self) -> AsyncIterator[array[int]]: ...


@dataclass(frozen=True)
class LiveTurn:
    id: int
    seconds_alone: float
    heard: HeardLive


@dataclass(frozen=True)
class SettledTurn:
    id: int
    seconds_alone: float
    heard: Heard
    start: datetime
    end: datetime


class Hearing:
    def __init__(
        self,
        listener: Listener,
        clock: Clock,
        *,
        take: Callable[[LiveTurn | SettledTurn | TurnGone], None],
    ) -> None:
        self._listener = listener
        self._clock = clock
        self._take = take
        self._started = clock.now()
        self._recordings = Recordings(listener.streaming)
        self._shown: set[int] = set()
        self._to_settle: list[Ended] = []
        self._handed_in = asyncio.Event()
        self._ended_some = asyncio.Event()
        self._idle = asyncio.Event()
        self._idle.set()
        self._work = (started(self._follow()), started(self._settle()))

    async def record(self, arriving: ArrivingSound) -> None:
        try:
            async for samples in arriving:
                self._recordings.arrived(arriving.id, samples, rate=arriving.rate, at=self._now())
                self._something_to_hear()
        finally:
            self._recordings.leave(arriving.id)
            self._something_to_hear()

    def stop(self) -> None:
        for work in self._work:
            work.cancel()

    async def over(self) -> None:
        await first_done(*self._work)

    async def heard_everything(self) -> bool:
        await first_done(self._idle.wait(), *self._work)
        return self._idle.is_set()

    def _now(self) -> float:
        return (self._clock.now() - self._started).total_seconds()

    def _something_to_hear(self) -> None:
        self._idle.clear()
        self._handed_in.set()

    async def _follow(self) -> None:
        while True:
            await self._handed_in.wait()
            self._handed_in.clear()
            while steps := self._recordings.next_steps():
                await self._hear(steps)
            self._sort_out(self._recordings.every_step_heard(now=self._now()))
            self._rest_if_done()

    async def _hear(self, steps: Sequence[DiarizerStep]) -> None:
        chances = await self._listener.who_talks(steps)
        self._sort_out(self._recordings.heard(steps, chances, now=self._now()))
        await self._show_live()

    def _sort_out(self, turns: Iterable[Ended | TurnGone]) -> None:
        for each in turns:
            if isinstance(each, TurnGone):
                self._tell(each)
            else:
                self._to_settle.append(each)
                self._ended_some.set()

    async def _show_live(self) -> None:
        shown = [each for each in self._recordings.still_talking() if self._follows_what_is_shown(each)]
        if not shown:
            return
        for each, heard in zip(shown, await self._listener.live([each.sound for each in shown]), strict=True):
            if heard is not None:
                self._tell(LiveTurn(each.turn, each.sound.seconds_alone, heard))

    async def _settle(self) -> None:
        while True:
            await self._ended_some.wait()
            while self._to_settle:
                self._tell(await self._settled(self._to_settle[0]))
                del self._to_settle[0]
            self._ended_some.clear()
            self._rest_if_done()

    async def _settled(self, ended: Ended) -> SettledTurn | TurnGone:
        heard = await self._listener.settled(ended.clearest_first)
        if heard is None:
            return TurnGone(ended.turn)
        clearest = ended.clearest_first[0]
        start = self._started + timedelta(seconds=clearest.whole.starts_at)
        return SettledTurn(
            ended.turn, clearest.seconds_alone, heard, start, start + timedelta(seconds=clearest.whole.seconds)
        )

    def _tell(self, what: LiveTurn | SettledTurn | TurnGone) -> None:
        if isinstance(what, TurnGone):
            self._shown.discard(what.id)
        else:
            self._shown.add(what.id)
        self._take(what)

    def _follows_what_is_shown(self, talking: StillTalking) -> bool:
        return talking.turn in self._shown or all(
            each.turn in self._shown or each.turn > talking.turn for each in self._to_settle
        )

    def _rest_if_done(self) -> None:
        if not self._to_settle and self._recordings.all_over:
            self._idle.set()
