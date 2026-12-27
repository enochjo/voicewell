import asyncio
import itertools
import logging
import math
from array import array
from collections.abc import AsyncIterator, Callable, Coroutine, Sequence
from dataclasses import dataclass, replace
from typing import Protocol, Self

import torch

from voicewell.session.config import TurnEntries
from voicewell.session.hearing.build import DIARIZER_FRAME_SAMPLES, RATE
from voicewell.session.hearing.ear import Clearness, Ear
from voicewell.session.hearing.lining_up import Loudness, line_up
from voicewell.session.hearing.listener import DiarizerStep, Heard, Listener, Streaming, Stretch
from voicewell.session.hearing.sound import Sound
from voicewell.session.hearing.turns import Talk, TurnsOnAPhone
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import started

__all__ = ["HeardTurn", "Hearing", "Listener", "TurnGone"]

log = logging.getLogger(__name__)

_AROUND_A_TURN = RATE // 5
_KEEPS_UP_WITHIN_SECONDS = 1.5
_PHONES = 3
_TELLS_A_VOICE_SECONDS = 0.4


class Recording(Protocol):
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
class _Span:
    phone: "_Phone"
    since: float
    to: float
    alone: tuple[tuple[float, float], ...]

    @property
    def seconds(self) -> float:
        return self.to - self.since

    def later_by(self, seconds: float) -> Self:
        alone = tuple((since + seconds, to + seconds) for since, to in self.alone)
        return replace(self, since=self.since + seconds, to=self.to + seconds, alone=alone)

    @property
    def seconds_alone(self) -> float:
        return sum(to - since for since, to in self.alone)


def _shared(*spans: _Span) -> float:
    return max(0.0, min(span.to for span in spans) - max(span.since for span in spans))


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
        self._phones: dict[str, _Phone] = {}
        self._ear = Ear(entries.clearer_by_decibels)
        self._counted: dict[int, _Span] = {}
        self._numbers: dict[tuple[str, Talk], int] = {}
        self._heard_through: str | None = None
        self._turns = 0
        self._shown: set[int] = set()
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
        phone = self._phones[recording.name] = _Phone(recording, self._entries, self._listener.streaming)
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
                self._let_go(name)
            self._forget_what_every_phone_is_past()
            self._rest_if_done()

    def _let_go(self, name: str) -> None:
        phone = self._phones[name]
        for talk in phone.turns.rest():
            self._end(phone, talk)
        self._listener.forget(name)
        del self._phones[name]

    def _forget_what_every_phone_is_past(self) -> None:
        since = min((phone.past for phone in self._phones.values()), default=math.inf)
        since -= self._entries.phones_apart_seconds
        self._counted = {turn: span for turn, span in self._counted.items() if span.to >= since}
        for phone in self._phones.values():
            phone.forget_before(since)

    def _next_steps(self) -> list[DiarizerStep]:
        steps = (phone.next_step() for phone in self._phones.values())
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
            for talk in ended:
                self._end(phone, talk)
        if ear is not None:
            await self._show_live(self._phones[ear])

    def _end(self, phone: "_Phone", talk: Talk) -> None:
        turn, said = self._number(phone, talk), phone.when(talk)
        ear = None if self._heard_through is None else self._phones.get(self._heard_through)
        still_heard = () if ear is None or ear is phone else ear.talking
        if turn not in self._counted and self._already_heard(said, still_heard):
            self._tell(TurnGone(turn))
            return
        self._counted[turn] = said
        self._to_settle.append(_Ended(turn, said.seconds_alone, self._through_every_phone(turn, said)))
        self._ended_some.set()

    def _through_every_phone(self, turn: int, said: _Span) -> tuple[Stretch, ...]:
        heard = {said.phone: said.phone.stretch(said, turn)}
        for phone in self._phones.values():
            if phone is not said.phone and (late := self._late(said, phone)) is not None:
                stretch = phone.stretch(said.later_by(late), turn)
                if len(stretch.samples) >= said.seconds * RATE:
                    heard[phone] = stretch
        clearest_last = sorted(heard, key=lambda phone: phone.clearness.of(heard[phone].samples_alone))
        return tuple(heard[phone] for phone in clearest_last[-_PHONES:])

    def _late(self, said: _Span, phone: "_Phone") -> float | None:
        if not phone.sound.end:
            return None
        apart = self._entries.phones_apart_seconds
        lined_up = line_up(said.phone.loudness(said, around=0.0), within=phone.loudness(said, around=apart))
        return lined_up.seconds_late if lined_up.likeness >= self._entries.same_speech else None

    def _already_heard(self, said: _Span, still_heard: Sequence[_Span]) -> bool:
        apart = self._entries.phones_apart_seconds
        around = replace(said, since=said.since - apart, to=said.to + apart)
        near: dict[_Phone, list[_Span]] = {}
        for span in (*self._counted.values(), *still_heard):
            if span.phone is not said.phone and _shared(span, around):
                near.setdefault(span.phone, []).append(span)
        heard = sum(self._seconds_heard(said, phone, turns) for phone, turns in near.items())
        return heard > self._entries.heard_already * said.seconds

    def _seconds_heard(self, said: _Span, phone: "_Phone", turns: Sequence[_Span]) -> float:
        if (late := self._late(said, phone)) is not None:
            return sum(_shared(said.later_by(late), turn) for turn in turns)
        return sum(_shared(said, one, other) for one, other in itertools.combinations(turns, 2))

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
                    self._tell(TurnGone(turn))

    async def _show_live(self, ear: "_Phone") -> None:
        talks = [
            talk
            for talk in ear.turns.open
            if talk.seconds >= self._entries.shown_after_seconds
            and (self._number(ear, talk) in self._counted or not self._already_heard(ear.when(talk), ()))
            and self._follows_what_is_shown(self._number(ear, talk))
        ]
        if not talks:
            return
        heard = await self._listener.live([ear.stretch(ear.when(talk), self._number(ear, talk)) for talk in talks])
        for talk, each in zip(talks, heard, strict=True):
            if each.words:
                self._tell(HeardTurn(self._number(ear, talk), ear.when(talk).seconds_alone, each, settled=False))

    async def _settle(self) -> None:
        while True:
            await self._ended_some.wait()
            self._ended_some.clear()
            turns = self._to_settle.copy()
            settled = await self._listener.settled([ended.through for ended in turns])
            for ended, each in zip(turns, settled, strict=True):
                heard = any((each.words, *each.other_hearings))
                self._tell(
                    HeardTurn(ended.turn, ended.seconds_alone, each, settled=True) if heard else TurnGone(ended.turn)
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
        if not self._to_settle and not self._phones:
            self._idle.set()


class _Phone:
    def __init__(self, recording: Recording, entries: TurnEntries, streaming: Streaming) -> None:
        self.name = recording.name
        self.sound = Sound(recording.rate)
        self.clearness = Clearness()
        self.turns = TurnsOnAPhone(entries)
        self.left = False
        self._loudness = Loudness()
        self._streaming = streaming
        self._kept = (
            entries.longest_seconds
            + max(entries.pause_seconds, entries.pause_seconds_when_long)
            + _KEEPS_UP_WITHIN_SECONDS
            + entries.phones_apart_seconds
        )
        self._next_frame = 0

    def arrived(self, samples: array[int], *, at: float) -> None:
        before = self.sound.end
        self.sound.add(samples, at=at)
        new = self.sound.between(before, end=self.sound.end)
        self.clearness.hear(new)
        self._loudness.hear(new)

    def leave(self) -> None:
        self.sound.end_in_silence(max(self._streaming.first_chunk, self._streaming.chunk) / RATE)
        self.left = True

    @property
    def heard_until(self) -> float:
        return self.sound.time(self.sound.end)

    def next_step(self) -> DiarizerStep | None:
        streaming, frame = self._streaming, self._next_frame
        begin = max(0, frame * DIARIZER_FRAME_SAMPLES - streaming.reach_back)
        end = begin + (streaming.chunk if frame else streaming.first_chunk)
        if end > self.sound.end:
            return None
        self._next_frame += streaming.frames_per_step
        return DiarizerStep(self.name, self.sound.between(begin, end=end), frame, self._time(frame))

    @property
    def past(self) -> float:
        return self._time(min([self._next_frame, *(talk.first for talk in self.turns.unfinished)]))

    def forget_before(self, since: float) -> None:
        if self.sound.end:
            self._loudness.forget_before(self.sound.place(since))
            self.sound.forget_before(self.sound.place(min(self.past, self.heard_until - self._kept)) - _AROUND_A_TURN)

    def loudness(self, span: _Span, *, around: float) -> torch.Tensor:
        start, end = self.sound.place(span.since - around), self.sound.place(span.to + around)
        return self._loudness.between(start, end=end)

    @property
    def talking(self) -> Sequence[_Span]:
        return tuple(self.when(talk) for talk in self.turns.open)

    def when(self, talk: Talk) -> _Span:
        alone = tuple((self._time(part.first), self._time(part.last)) for part in self.turns.alone(talk))
        return _Span(self, self._time(talk.first), self._time(talk.last), alone)

    def stretch(self, span: _Span, turn: int) -> Stretch:
        start = max(0, self.sound.place(span.since) - _AROUND_A_TURN)
        samples = self.sound.between(start, end=self.sound.place(span.to) + _AROUND_A_TURN)
        alone = tuple((self.sound.place(since) - start, self.sound.place(to) - start) for since, to in span.alone)
        if span.seconds_alone < _TELLS_A_VOICE_SECONDS:
            alone = ((0, len(samples)),)
        return Stretch(turn, self.name, samples, alone, self.sound.time(start))

    def _time(self, frame: int) -> float:
        return self.sound.time(frame * DIARIZER_FRAME_SAMPLES)
