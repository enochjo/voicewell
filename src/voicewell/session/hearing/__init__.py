import asyncio
import logging
from array import array
from collections.abc import AsyncIterator, Callable, Coroutine, Sequence
from dataclasses import dataclass, replace
from typing import Protocol, Self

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
_KEPT_FOR_OTHER_PHONES = 18 * RATE
_PHONES = 3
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
class _Span:
    phone: str
    since: float
    to: float

    def shared_with(self, other: Self) -> float:
        return max(0.0, min(self.to, other.to) - max(self.since, other.since))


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
        self._phones: dict[str, _Phone] = {}
        self._ear = Ear(entries.clearer_by_decibels)
        self._counted: dict[int, _Span] = {}
        self._numbers: dict[tuple[str, Talk], int] = {}
        self._heard_through: str | None = None
        self._turns = 0
        self._to_settle: list[tuple[Stretch, ...]] = []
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
            for name in [name for name, phone in self._phones.items() if phone.left]:
                self._listener.forget(name)
                del self._phones[name]
            self._rest_if_done()

    def _next_steps(self) -> list[DiarizerStep]:
        steps = (phone.next_step(self._listener) for phone in self._phones.values())
        return [step for step in steps if step is not None]

    async def _hear(self, steps: Sequence[DiarizerStep]) -> None:
        chances = await self._listener.who_talks(steps)
        ear = self._ear.choose(
            {
                name: phone.clearness.decibels
                for name, phone in self._phones.items()
                if self._now() - phone.heard_until < _KEEPS_UP_WITHIN_SECONDS
            }
        )
        self._hears_through(ear)
        by_the_ear_first = sorted(zip(steps, chances, strict=True), key=lambda each: each[0].phone != ear)
        for step, chance in by_the_ear_first:
            phone = self._phones[step.phone]
            ended = phone.turns.take(step.first_frame, chance)
            still_heard = () if ear is None or ear == step.phone else self._phones[ear].talking
            for talk in ended:
                self._end(phone, talk, still_heard)
            phone.sound.forget_before(phone.needed_from)
        if ear is not None:
            await self._show_live(self._phones[ear])

    def _end(self, phone: "_Phone", talk: Talk, still_heard: "Sequence[_Span]") -> None:
        turn = self._number(phone, talk)
        if turn not in self._counted and self._already_heard(phone.when(talk), still_heard):
            self._take(TurnGone(turn))
            return
        self._counted[turn] = phone.when(talk)
        self._to_settle.append(self._through_every_phone(phone.stretch(talk, turn)))
        self._ended_some.set()

    def _through_every_phone(self, stretch: Stretch) -> tuple[Stretch, ...]:
        others = [phone for phone in self._phones.values() if phone.name != stretch.phone and phone.sound.end]
        heard = [stretch, *(phone.also_heard(stretch) for phone in others)]
        whole = [each for each in heard if len(each.samples) == len(stretch.samples)]
        return tuple(sorted(whole, key=lambda each: self._phones[each.phone].clearness.of(each.samples))[-_PHONES:])

    def _already_heard(self, span: _Span, still_heard: Sequence[_Span]) -> bool:
        elsewhere = [other for other in (*self._counted.values(), *still_heard) if other.phone != span.phone]
        heard = sum(span.shared_with(other) for other in elsewhere)
        return heard > self._entries.heard_already * (span.to - span.since)

    def _number(self, phone: "_Phone", talk: Talk) -> int:
        begun = phone.name, replace(talk, last=talk.first)
        if begun not in self._numbers:
            self._turns += 1
            self._numbers[begun] = self._turns
        return self._numbers[begun]

    def _hears_through(self, ear: str | None) -> None:
        was, self._heard_through = self._heard_through, ear
        if was is not None and was != ear and was in self._phones:
            its = self._phones[was]
            for turn in [self._number(its, talk) for talk in its.turns.open]:
                if turn not in self._counted:
                    self._take(TurnGone(turn))

    async def _show_live(self, ear: "_Phone") -> None:
        talks = [
            talk
            for talk in ear.turns.open
            if ear.seconds(talk) >= self._entries.shown_after_seconds
            and (self._number(ear, talk) in self._counted or not self._already_heard(ear.when(talk), ()))
        ]
        if not talks:
            return
        heard = await self._listener.live([ear.stretch(talk, self._number(ear, talk)) for talk in talks])
        for talk, each in zip(talks, heard, strict=True):
            if each.words:
                self._take(HeardTurn(self._number(ear, talk), ear.seconds(talk), each, settled=False))

    async def _settle(self) -> None:
        while True:
            await self._ended_some.wait()
            self._ended_some.clear()
            turns = self._to_settle.copy()
            for (stretch, *_), each in zip(turns, await self._listener.settled(turns), strict=True):
                seconds = max(0.0, (len(stretch.samples) - 2 * _AROUND_A_TURN) / RATE)
                heard = any((each.words, *each.other_hearings))
                self._take(HeardTurn(stretch.turn, seconds, each, settled=True) if heard else TurnGone(stretch.turn))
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
        self.sound.end_in_silence(_SILENCE_AFTER_THE_LAST_WORD)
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
        first = min([self._next_frame, *(talk.first for talk in self.turns.unfinished)]) * self._frame
        return max(0, min(first, self.sound.end - _KEPT_FOR_OTHER_PHONES) - 2 * _AROUND_A_TURN)

    @property
    def talking(self) -> Sequence[_Span]:
        return tuple(self.when(talk) for talk in self.turns.open)

    def seconds(self, talk: Talk) -> float:
        return (talk.last - talk.first) * self._frame / RATE

    def when(self, talk: Talk) -> _Span:
        return _Span(self.name, self.sound.time(talk.first * self._frame), self.sound.time(talk.last * self._frame))

    def stretch(self, talk: Talk, turn: int) -> Stretch:
        start = max(0, talk.first * self._frame - _AROUND_A_TURN)
        samples = self.sound.between(start, end=talk.last * self._frame + _AROUND_A_TURN)
        return Stretch(turn, self.name, samples, self.sound.time(start))

    def also_heard(self, stretch: Stretch) -> Stretch:
        start = self.sound.place(stretch.starts_at)
        return replace(stretch, phone=self.name, samples=self.sound.between(start, end=start + len(stretch.samples)))
