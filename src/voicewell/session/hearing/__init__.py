import asyncio
import logging
from array import array
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Protocol

from voicewell.session.config import TurnEntries
from voicewell.session.hearing.build import RATE
from voicewell.session.hearing.ear import Clearness, Ear
from voicewell.session.hearing.listener import DiarizerStep, Heard, Listener, Stretch
from voicewell.session.hearing.sound import Sound
from voicewell.session.hearing.turns import Talk, TurnsOnAPhone
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import started

__all__ = ["HeardTurn", "Hearing", "Listener", "TurnGone"]

log = logging.getLogger(__name__)

_AROUND_A_TURN = RATE // 5
_KEEPS_UP_WITHIN_SECONDS = 1.5
_SILENCE_AFTER_THE_LAST_WORD = 3.0


class Recording(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def rate(self) -> int: ...

    def __aiter__(self) -> AsyncIterator[array[int]]: ...


@dataclass(frozen=True)
class HeardTurn:
    id: int
    seconds: float
    heard: Heard
    settled: bool


@dataclass(frozen=True)
class TurnGone:
    id: int


@dataclass(frozen=True)
class _Ended:
    id: int
    stretch: Stretch


class Hearing:
    def __init__(
        self,
        listener: Listener,
        clock: Clock,
        entries: TurnEntries,
        take: Callable[[HeardTurn | TurnGone], None],
    ) -> None:
        self._listener = listener
        self._clock = clock
        self._entries = entries
        self._take = take
        self._started = clock.now()
        self._phones: dict[str, _Phone] = {}
        self._ear = Ear(entries.clearer_by_decibels)
        self._counted: list[tuple[float, float]] = []
        self._shown: dict[tuple[str, int], int] = {}
        self._turns = 0
        self._to_settle: list[_Ended] = []
        self._work: list[asyncio.Task[None]] = []
        self._handed_in = asyncio.Event()
        self._ended_some = asyncio.Event()
        self._idle = asyncio.Event()
        self._idle.set()
        self._lost = asyncio.Event()
        self._stopped = False

    async def record(self, recording: Recording) -> None:
        assert recording.name not in self._phones, "every Recording has a name of its own"
        if self._stopped:
            return
        phone = self._phones[recording.name] = _Phone(recording, self._entries)
        if not self._work:
            self._work = [started(self._until_lost(self._follow())), started(self._until_lost(self._settle()))]
        try:
            async for samples in recording:
                phone.arrived(samples, at=self._now())
                self._something_to_hear()
        except Exception:
            log.exception("The Recording of %s failed, so it alone has ended", recording.name)
        finally:
            phone.leave()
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

    async def _until_lost(self, work: "asyncio._CoroutineLike[None]") -> None:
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
            for name in [name for name, phone in self._phones.items() if phone.left]:
                self._listener.forget(name)
                del self._phones[name]
            self._rest_if_done()

    def _next_steps(self) -> list[DiarizerStep]:
        steps = (phone.next_step(self._listener) for phone in self._phones.values())
        return [step for step in steps if step is not None]

    async def _hear(self, steps: list[DiarizerStep]) -> None:
        chances = await self._listener.who_talks(steps)
        ear = self._ear.choose(
            {
                name: phone.clearness.decibels
                for name, phone in self._phones.items()
                if self._now() - phone.heard_until < _KEEPS_UP_WITHIN_SECONDS
            }
        )
        by_the_ear_first = sorted(zip(steps, chances, strict=True), key=lambda each: each[0].phone != ear)
        for step, chance in by_the_ear_first:
            phone = self._phones[step.phone]
            for talk in phone.turns.take(step.first_frame, chance):
                self._end(phone, talk)
            phone.sound.forget_before(phone.needed_from)
        if ear is not None:
            await self._show_live(self._phones[ear])

    def _end(self, phone: "_Phone", talk: Talk) -> None:
        shown = self._shown.pop((phone.name, talk.first), None)
        stretch = phone.stretch(talk)
        since, to = phone.when(talk)
        if self._already_heard(since, to):
            if shown is not None:
                self._take(TurnGone(shown))
            return
        self._counted.append((since, to))
        self._to_settle.append(_Ended(self._new_turn() if shown is None else shown, stretch))
        self._ended_some.set()

    def _already_heard(self, since: float, to: float) -> bool:
        heard = sum(max(0.0, min(to, other_to) - max(since, other)) for other, other_to in self._others(since, to))
        return heard > self._entries.heard_already * (to - since)

    def _others(self, since: float, to: float) -> list[tuple[float, float]]:
        return [each for each in self._counted if each[1] > since and each[0] < to]

    def _new_turn(self) -> int:
        self._turns += 1
        return self._turns

    async def _show_live(self, ear: "_Phone") -> None:
        talks = [
            talk
            for talk in ear.turns.open
            if ear.seconds(talk) >= self._entries.shown_after_seconds and not self._already_heard(*ear.when(talk))
        ]
        if not talks:
            return
        heard = await self._listener.live([ear.stretch(talk) for talk in talks])
        for talk, each in zip(talks, heard, strict=True):
            if any(each.hearings):
                turn = self._shown.setdefault((ear.name, talk.first), 0) or self._new_turn()
                self._shown[ear.name, talk.first] = turn
                self._take(HeardTurn(turn, ear.seconds(talk), each, settled=False))

    async def _settle(self) -> None:
        while True:
            await self._ended_some.wait()
            self._ended_some.clear()
            turns = self._to_settle.copy()
            heard = await self._listener.settled([turn.stretch for turn in turns])
            for turn, each in zip(turns, heard, strict=True):
                seconds = max(0.0, (len(turn.stretch.samples) - 2 * _AROUND_A_TURN) / RATE)
                self._take(HeardTurn(turn.id, seconds, each, settled=True) if any(each.hearings) else TurnGone(turn.id))
            del self._to_settle[: len(turns)]
            self._rest_if_done()

    def _rest_if_done(self) -> None:
        if not self._to_settle and not self._phones:
            self._idle.set()


class _Phone:
    def __init__(self, recording: Recording, entries: TurnEntries) -> None:
        self.name = recording.name
        self.sound = Sound(recording.rate)
        self.clearness = Clearness()
        self.turns = TurnsOnAPhone(entries)
        self.left = False
        self._next_frame = 0
        self._frame = 1

    def arrived(self, samples: array[int], *, at: float) -> None:
        before = self.sound.end
        self.sound.add(samples, at=at)
        self.clearness.hear(self.sound.between(before, end=self.sound.end))

    def leave(self) -> None:
        self.sound.add_silence(_SILENCE_AFTER_THE_LAST_WORD)
        self.left = True

    @property
    def heard_until(self) -> float:
        return self.sound.time(self.sound.end)

    def next_step(self, listener: Listener) -> DiarizerStep | None:
        streaming, frame = listener.streaming, self._next_frame
        self._frame = streaming.frame_samples
        begin = max(0, frame * streaming.frame_samples - streaming.reach_back)
        end = begin + (streaming.chunk if frame else streaming.first_chunk)
        if end > self.sound.end:
            return None
        self._next_frame += streaming.frames_per_step
        return DiarizerStep(
            self.name, self.sound.between(begin, end=end), frame, self.sound.time(frame * streaming.frame_samples)
        )

    @property
    def needed_from(self) -> int:
        first = min([self._next_frame, *(talk.first for talk in self.turns.open)]) * self._frame
        return max(0, first - 2 * _AROUND_A_TURN)

    def seconds(self, talk: Talk) -> float:
        return (talk.last - talk.first) * self._frame / RATE

    def when(self, talk: Talk) -> tuple[float, float]:
        return self.sound.time(talk.first * self._frame), self.sound.time(talk.last * self._frame)

    def stretch(self, talk: Talk) -> Stretch:
        start = max(0, talk.first * self._frame - _AROUND_A_TURN)
        samples = self.sound.between(start, end=talk.last * self._frame + _AROUND_A_TURN)
        return Stretch(self.name, samples, self.sound.time(start))
