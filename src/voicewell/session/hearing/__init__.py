import asyncio
import logging
import math
from array import array
from collections.abc import AsyncIterator, Callable, Coroutine, Sequence
from dataclasses import dataclass
from typing import Protocol

from voicewell.session.config import TurnEntries
from voicewell.session.hearing.ear import Ear
from voicewell.session.hearing.listener import DiarizerStep, Heard, Listener, Stretch
from voicewell.session.hearing.recording import Recording, Speech
from voicewell.session.hearing.same_speech import TurnsThatCount, through_the_clearest
from voicewell.session.hearing.turns import Talk
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import started

__all__ = ["HeardTurn", "Hearing", "TurnGone"]

log = logging.getLogger(__name__)


class ArrivingSound(Protocol):
    @property
    def name(self) -> str: ...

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
class _Ended:
    turn: int
    seconds_alone: float
    through: tuple[Stretch, ...]


class Hearing:
    def __init__(
        self,
        listener: Listener,
        clock: Clock,
        entries: TurnEntries,
        *,
        take: Callable[[HeardTurn | TurnGone], None],
    ) -> None:
        self._listener = listener
        self._clock = clock
        self._entries = entries
        self._take = take
        self._started = clock.now()
        self._recordings: dict[str, Recording] = {}
        self._ear = Ear(entries.clearer_by_decibels)
        self._that_count = TurnsThatCount(entries)
        self._numbers: dict[tuple[str, Talk], int] = {}
        self._shown: set[int] = set()
        self._to_settle: list[_Ended] = []
        self._work: list[asyncio.Task[None]] = []
        self._handed_in = asyncio.Event()
        self._ended_some = asyncio.Event()
        self._idle = asyncio.Event()
        self._idle.set()
        self._lost = asyncio.Event()
        self._stopped = False

    async def record(self, arriving: ArrivingSound) -> None:
        if self._stopped:
            return
        if not self._work:
            self._work = [started(self._until_lost(self._follow())), started(self._until_lost(self._settle()))]
        name = arriving.name
        try:
            async for samples in arriving:
                now = self._now()
                if name not in self._recordings:
                    self._recordings[name] = Recording(
                        name, arriving.rate, self._entries, streaming=self._listener.streaming, starts_at=now
                    )
                self._recordings[name].arrived(samples, at=now)
                self._something_to_hear()
        except Exception:
            log.exception("A Recording failed, so it alone has ended")
        finally:
            if name in self._recordings:
                self._recordings[name].leave()
                self._something_to_hear()

    def stop(self) -> None:
        self._stopped = True
        for work in self._work:
            work.cancel()
        self._idle.set()

    async def lost(self) -> None:
        await self._lost.wait()

    async def heard_everything(self) -> None:
        await self._idle.wait()

    def _now(self) -> float:
        return (self._clock.now() - self._started).total_seconds()

    def _something_to_hear(self) -> None:
        self._idle.clear()
        self._handed_in.set()

    async def _until_lost(self, work: Coroutine[object, object, None]) -> None:
        try:
            await work
        except Exception:
            log.exception("Hearing failed, so the session is lost")
            self._lost.set()

    async def _follow(self) -> None:
        while True:
            await self._handed_in.wait()
            self._handed_in.clear()
            while steps := self._next_steps():
                await self._hear(steps)
            self._let_go_of_what_has_ended()
            self._forget_what_every_recording_is_past()
            self._rest_if_done()

    def _let_go_of_what_has_ended(self) -> None:
        for recording in [recording for recording in self._recordings.values() if recording.left]:
            for said in recording.rest():
                self._end(said)
            self._listener.forget(recording.name)
            del self._recordings[recording.name]

    def _forget_what_every_recording_is_past(self) -> None:
        since = min((recording.past for recording in self._recordings.values()), default=math.inf)
        since -= self._entries.phones_apart_seconds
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
            zip(steps, chances, strict=True), key=lambda each: each[0].recording != self._ear.recording
        ):
            for said in self._recordings[step.recording].ended(step, chance):
                self._end(said)
        await self._show_live()

    def _choose_the_ear(self) -> None:
        before, now = self._through_the_ear, self._now()
        self._ear.choose(
            {
                name: recording.clearness.decibels
                for name, recording in self._recordings.items()
                if recording.keeps_up(now)
            }
        )
        if before is not None and before is not self._through_the_ear:
            for turn in [self._number(said) for said in before.open]:
                if turn not in self._that_count:
                    self._tell(TurnGone(turn))

    @property
    def _through_the_ear(self) -> Recording | None:
        return None if self._ear.recording is None else self._recordings.get(self._ear.recording)

    def _end(self, said: Speech) -> None:
        turn, ear = self._number(said), self._through_the_ear
        still_heard = [] if ear is None or ear is said.recording else ear.open
        if not self._that_count.count(turn, said, still_heard=still_heard):
            self._tell(TurnGone(turn))
            return
        through = through_the_clearest(turn, said, self._recordings.values())
        self._to_settle.append(_Ended(turn, said.seconds_alone, through))
        self._ended_some.set()

    def _number(self, said: Speech) -> int:
        return self._numbers.setdefault((said.recording.name, said.begun), len(self._numbers) + 1)

    async def _show_live(self) -> None:
        ear = self._through_the_ear
        talking = {} if ear is None else {self._number(said): said for said in ear.open}
        shown = {
            turn: said
            for turn, said in talking.items()
            if said.seconds >= self._entries.shown_after_seconds
            and self._that_count.would_count(turn, said, still_heard=())
            and self._follows_what_is_shown(turn)
        }
        if not shown:
            return
        stretches = [said.recording.stretch(said, turn) for turn, said in shown.items()]
        for stretch, each in zip(stretches, await self._listener.live(stretches), strict=True):
            if each.hearings:
                self._tell(HeardTurn(stretch.turn, shown[stretch.turn].seconds_alone, each, settled=False))

    async def _settle(self) -> None:
        while True:
            await self._ended_some.wait()
            self._ended_some.clear()
            turns = self._to_settle.copy()
            settled = await self._listener.settled([ended.through for ended in turns])
            for ended, each in zip(turns, settled, strict=True):
                self._tell(
                    HeardTurn(ended.turn, ended.seconds_alone, each, settled=True)
                    if each.hearings
                    else TurnGone(ended.turn)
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
        return turn in self._shown or all(ended.turn in self._shown or ended.turn > turn for ended in self._to_settle)

    def _rest_if_done(self) -> None:
        if not self._to_settle and not self._recordings:
            self._idle.set()
