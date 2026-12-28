import asyncio
import logging
import math
from array import array
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from voicewell.session.hearing.ear import the_ear
from voicewell.session.hearing.listener import DiarizerStep, EndedTurn, Heard, Listener, RecordingId
from voicewell.session.hearing.recording import Recording, Speech, TurnKey
from voicewell.session.hearing.same_speech import TurnsThatCount, through_the_clearest
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import first_done, started

__all__ = ["HeardTurn", "Hearing", "TurnGone"]

log = logging.getLogger(__name__)

_SHOWN_AFTER_SECONDS = 0.8


class ArrivingSound(Protocol):
    @property
    def id(self) -> RecordingId: ...

    @property
    def rate(self) -> int: ...

    def __aiter__(self) -> AsyncIterator[array[int]]: ...


@dataclass(frozen=True)
class HeardTurn:
    id: int
    seconds_alone: float
    heard: Heard
    settled: bool


@dataclass(frozen=True)
class TurnGone:
    id: int


@dataclass(frozen=True)
class _ToSettle:
    ended: EndedTurn
    seconds_alone: float


class Hearing:
    def __init__(
        self,
        listener: Listener,
        clock: Clock,
        *,
        take: Callable[[HeardTurn | TurnGone], None],
    ) -> None:
        self._listener = listener
        self._clock = clock
        self._take = take
        self._started = clock.now()
        self._recordings: dict[RecordingId, Recording] = {}
        self._ear: Recording | None = None
        self._that_count = TurnsThatCount()
        self._numbers: dict[TurnKey, int] = {}
        self._shown: set[int] = set()
        self._to_settle: list[_ToSettle] = []
        self._handed_in = asyncio.Event()
        self._ended_some = asyncio.Event()
        self._idle = asyncio.Event()
        self._idle.set()
        self._work = (started(self._follow()), started(self._settle()))

    async def record(self, arriving: ArrivingSound) -> None:
        recording = None
        try:
            async for samples in arriving:
                now = self._now()
                if recording is None:
                    recording = self._recordings[arriving.id] = Recording(
                        arriving.id, arriving.rate, streaming=self._listener.streaming
                    )
                recording.arrived(samples, at=now)
                self._something_to_hear()
        except Exception:
            log.exception("A Recording failed, so it alone has ended")
        finally:
            if recording is not None:
                recording.leave()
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
            while steps := self._next_steps():
                await self._hear(steps)
            self._let_go_of_what_has_ended()
            self._end_what_nobody_else_still_hears()
            self._forget_what_every_recording_is_past()
            self._rest_if_done()

    def _let_go_of_what_has_ended(self) -> None:
        for recording in [recording for recording in self._recordings.values() if recording.left]:
            for said in recording.rest():
                self._end(said)
            self._listener.forget(recording.id)
            del self._recordings[recording.id]
            if recording is self._ear:
                self._ear = None

    def _end_what_nobody_else_still_hears(self) -> None:
        now = self._now()
        heard = [said for recording in self._recordings.values() if recording.keeps_up(now) for said in recording.open]
        for said in self._that_count.waiting:
            if self._that_count.would_count(said, still_heard=heard):
                self._end(said)

    def _forget_what_every_recording_is_past(self) -> None:
        since = min((recording.past for recording in self._recordings.values()), default=math.inf)
        self._that_count.forget_before(since)
        for recording in self._recordings.values():
            recording.forget_before(since)

    def _next_steps(self) -> list[DiarizerStep]:
        steps = (recording.next_step() for recording in self._recordings.values())
        return [step for step in steps if step is not None]

    async def _hear(self, steps: Sequence[DiarizerStep]) -> None:
        chances = await self._listener.who_talks(steps)
        self._choose_the_ear()
        for step, chance in sorted(
            zip(steps, chances, strict=True), key=lambda each: self._recordings[each[0].recording] is not self._ear
        ):
            for said in self._recordings[step.recording].ended(step, chance):
                self._end(said)
        await self._show_live()

    def _choose_the_ear(self) -> None:
        before, now = self._ear, self._now()
        self._ear = the_ear(
            before,
            {
                recording: recording.clearness.decibels
                for recording in self._recordings.values()
                if recording.keeps_up(now)
            },
        )
        if before is not None and before is not self._ear:
            for said in before.open:
                if said not in self._that_count:
                    self._tell(TurnGone(self._number(said)))

    @property
    def _open_on_the_ear(self) -> Sequence[Speech]:
        return () if self._ear is None else self._ear.open

    def _end(self, said: Speech) -> None:
        turn = self._number(said)
        if not self._that_count.count(said, still_heard=self._open_on_the_ear):
            self._tell(TurnGone(turn))
            return
        ended = through_the_clearest(turn, said, self._recordings.values())
        self._to_settle.append(_ToSettle(ended, said.seconds_alone))
        self._ended_some.set()

    def _number(self, said: Speech) -> int:
        return self._numbers.setdefault(said.turn, len(self._numbers) + 1)

    async def _show_live(self) -> None:
        still_open = self._open_on_the_ear
        shown = [
            (turn, said)
            for turn, said in [(self._number(said), said) for said in still_open]
            if said.seconds >= _SHOWN_AFTER_SECONDS
            and self._that_count.would_count(said, still_heard=still_open)
            and self._follows_what_is_shown(turn)
        ]
        if not shown:
            return
        stretches = [said.recording.stretch(said) for _, said in shown]
        for (turn, said), heard in zip(shown, await self._listener.live(stretches), strict=True):
            if heard is not None:
                self._tell(HeardTurn(turn, said.seconds_alone, heard, settled=False))

    async def _settle(self) -> None:
        while True:
            await self._ended_some.wait()
            self._ended_some.clear()
            turns = self._to_settle.copy()
            settled = await self._listener.settled([each.ended for each in turns])
            for each, heard in zip(turns, settled, strict=True):
                turn = each.ended.turn
                self._tell(
                    TurnGone(turn) if heard is None else HeardTurn(turn, each.seconds_alone, heard, settled=True)
                )
            del self._to_settle[: len(turns)]
            self._rest_if_done()

    def _tell(self, what: HeardTurn | TurnGone) -> None:
        match what:
            case HeardTurn(turn):
                self._shown.add(turn)
            case TurnGone(turn):
                self._shown.discard(turn)
        self._take(what)

    def _follows_what_is_shown(self, turn: int) -> bool:
        return turn in self._shown or all(
            each.ended.turn in self._shown or each.ended.turn > turn for each in self._to_settle
        )

    def _rest_if_done(self) -> None:
        if not self._to_settle and not self._recordings:
            self._idle.set()
