import asyncio
from array import array
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from voicewell.session.hearing.recordings import CarriesOn, Ended, PhraseGone, Recordings
from voicewell.session.ids import PhraseId
from voicewell.session.listener import DiarizerStep, Heard, HeardLive, Listener, RecordingId
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import Work, first_done

__all__ = ["CarriesOn", "Hearing", "LivePhrase", "PhraseGone", "SettledPhrase"]


@dataclass(frozen=True)
class LivePhrase:
    id: PhraseId
    carries_on: CarriesOn | None
    seconds_alone: float
    heard: HeardLive


@dataclass(frozen=True)
class SettledPhrase:
    id: PhraseId
    carries_on: CarriesOn | None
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
        take: Callable[[LivePhrase | SettledPhrase | PhraseGone], None],
        is_shown: Callable[[PhraseId], bool],
    ) -> None:
        self._listener = listener
        self._clock = clock
        self._take = take
        self._is_shown = is_shown
        self._started = clock.now()
        self._recordings = Recordings(listener.streaming)
        self._handed_in = asyncio.Event()
        self._ended_some = asyncio.Event()
        self._idle = asyncio.Event()
        self._idle.set()
        self._no_longer = asyncio.Event()
        self._work = Work()
        for work in (self._follow, self._settle):
            self._work.start(self._for_as_long_as(work))

    def arrived(self, recording: RecordingId, samples: array[int], *, rate: int) -> None:
        self._recordings.arrived(recording, samples, rate=rate, at=self._now())
        self._something_to_hear()

    def leave(self, recording: RecordingId) -> None:
        self._recordings.leave(recording)
        self._something_to_hear()

    def stop(self) -> None:
        self._work.stop()
        self._recordings.let_go()

    async def over(self) -> None:
        await self._no_longer.wait()

    async def heard_everything(self) -> bool:
        await first_done(self._idle.wait(), self._no_longer.wait())
        return self._idle.is_set()

    async def _for_as_long_as(self, work: Callable[[], Awaitable[None]]) -> None:
        try:
            await work()
        finally:
            self._no_longer.set()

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
        if self._recordings.caught_up_with_the_ear(steps):
            await self._show_live()

    def _sort_out(self, gone: Iterable[PhraseGone]) -> None:
        for phrase in gone:
            self._take(phrase)
        self._ended_some.set()

    async def _show_live(self) -> None:
        talking = self._recordings.to_show(is_shown=self._is_shown)
        if not talking:
            return
        stretches = {phrase: each.heard for phrase, each in talking.items()}
        for phrase, heard in (await self._listener.live(stretches)).items():
            self._take(LivePhrase(phrase, talking[phrase].carries_on, stretches[phrase].seconds_alone, heard))

    async def _settle(self) -> None:
        while True:
            await self._ended_some.wait()
            self._ended_some.clear()
            while (ended := self._recordings.next_to_settle()) is not None:
                self._take(await self._settled(ended))
                self._recordings.settled_the_next()
            self._rest_if_done()

    async def _settled(self, ended: Ended) -> SettledPhrase | PhraseGone:
        heard = await self._listener.settled(ended.clearest_first)
        if heard is None:
            return PhraseGone(ended.phrase, ended.carries_on)
        clearest = ended.clearest_first[0]
        start = self._started + timedelta(seconds=clearest.whole.starts_at)
        end = start + timedelta(seconds=clearest.whole.seconds)
        return SettledPhrase(ended.phrase, ended.carries_on, clearest.seconds_alone, heard, start, end)

    def _rest_if_done(self) -> None:
        if self._recordings.all_over:
            self._idle.set()
