import asyncio
from array import array
from collections.abc import Awaitable, Callable
from functools import partial

from voicewell.session.hearing.recordings import (
    Ask,
    CarriesOn,
    LivePhrase,
    PhraseGone,
    Recordings,
    SaidPhrase,
    SettledPhrase,
    WhatIsBeingSaid,
    WhatWasSaid,
    WhoTalks,
)
from voicewell.session.ids import PhraseId
from voicewell.session.listener import Listener, RecordingId
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import Work, first_done

__all__ = ["CarriesOn", "Hearing", "LivePhrase", "PhraseGone", "SaidPhrase", "SettledPhrase"]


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
        self._started = clock.now()
        self._recordings = Recordings(listener.streaming, began=self._started, take=take, is_shown=is_shown)
        self._handed_in = asyncio.Event()
        self._idle = asyncio.Event()
        self._idle.set()
        self._no_longer = asyncio.Event()
        self._work = Work()
        self._work.start(self._over_if_it_fails(self._follow))

    def arrived(self, recording: RecordingId, samples: array[int], *, rate: int) -> None:
        self._recordings.arrived(recording, samples, rate=rate, at=self._now())
        self._something_to_hear()

    def leave(self, recording: RecordingId) -> None:
        self._recordings.leave(recording)
        self._something_to_hear()

    def stop(self) -> None:
        self._work.stop()
        self._no_longer.set()
        self._recordings.let_go()

    async def over(self) -> None:
        await self._no_longer.wait()

    async def heard_everything(self) -> bool:
        await first_done(self._idle.wait(), self._no_longer.wait())
        return self._idle.is_set()

    async def _over_if_it_fails(self, work: Callable[[], Awaitable[None]]) -> None:
        try:
            await work()
        except Exception:
            self._no_longer.set()
            raise

    def _now(self) -> float:
        return (self._clock.now() - self._started).total_seconds()

    def _something_to_hear(self) -> None:
        self._idle.clear()
        self._handed_in.set()

    async def _follow(self) -> None:
        while True:
            await self._handed_in.wait()
            self._handed_in.clear()
            self._ask_on()

    def _ask_on(self) -> None:
        for ask in self._recordings.to_ask():
            self._work.start(self._over_if_it_fails(partial(self._answered, ask)))
        if self._recordings.all_heard:
            self._idle.set()

    async def _answered(self, ask: Ask) -> None:
        match ask:
            case WhoTalks(steps, then):
                then(await self._listener.who_talks(steps), now=self._now())
            case WhatIsBeingSaid(talking, then):
                then(await self._listener.live(talking))
            case WhatWasSaid(clearest_first, then):
                then(await self._listener.settled(clearest_first))
        self._ask_on()
