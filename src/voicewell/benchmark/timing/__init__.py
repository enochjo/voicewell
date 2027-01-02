import itertools
import statistics
from collections.abc import Awaitable, Callable, Mapping, MutableMapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal, Protocol

import torch

from voicewell.benchmark import Played, StoredRoom
from voicewell.session.ids import PhraseId
from voicewell.session.listener import (
    RATE,
    DiarizerStep,
    Heard,
    HeardAs,
    HeardLive,
    Listener,
    RememberedWhileHeld,
    Streaming,
    Stretch,
)
from voicewell.shared.clock import Clock
from voicewell.shared.languages import SpokenLanguage

__all__ = ["Ask", "Gauges", "RoomTimed", "Step", "TimedGpu", "timed", "told"]

_REPLAYS = 5
_TALKS = 0.5

type Kind = Literal["who_talks", "live", "settled", "judged"]
type _Words = Sequence[str]
type _Again = Callable[["_Replay"], Awaitable[_Words]]


@dataclass(frozen=True)
class Step:
    does: str
    seconds: float
    on_the_gpu_seconds: float


@dataclass(frozen=True)
class Gauges:
    gpu_busy: tuple[float, ...]
    cores_used: float


@dataclass(frozen=True)
class Ask:
    asked: Kind
    began: float
    seconds: float
    sound_seconds: float
    steps: tuple[Step, ...]
    replayed_seconds: tuple[float, ...]
    replays_that_differ: int


@dataclass(frozen=True)
class RoomTimed:
    room: str
    machine: str
    gauges: Gauges
    waits: tuple[float, ...]
    asks: tuple[Ask, ...]


class TimedGpu(Protocol):
    @property
    def listener(self) -> Listener: ...

    @property
    def machine(self) -> str: ...

    def steps(self) -> AbstractContextManager[Callable[[], Sequence[Step]]]: ...

    def gauges(self) -> AbstractContextManager[Callable[[], Gauges]]: ...


@dataclass(frozen=True)
class _Kept:
    asked: Kind
    began: datetime
    seconds: float
    sound_seconds: float
    steps: Callable[[], Sequence[Step]]
    words: _Words
    again: _Again


async def timed(
    room: StoredRoom, gpu: TimedGpu, *, clock: Clock, play: Callable[[Listener], Awaitable[Played]]
) -> RoomTimed:
    asked: list[_Kept] = []
    with gpu.gauges() as gauges:
        played = await play(_TimedListener(gpu, clock, keep=asked.append))
    kept = sorted(asked, key=lambda each: each.began)
    replays = [await _replayed(kept, clock) for _ in range(_REPLAYS)]
    asks = tuple(
        Ask(
            each.asked,
            (each.began - kept[0].began).total_seconds(),
            each.seconds,
            each.sound_seconds,
            tuple(each.steps()),
            tuple(replay[place].seconds for replay in replays),
            sum(replay[place].words != each.words for replay in replays),
        )
        for place, each in enumerate(kept)
    )
    waits = tuple(caption.shown_at - caption.end for caption in played.shown[0].captions)
    return RoomTimed(room.name, gpu.machine, gauges(), waits, asks)


def told(times: RoomTimed) -> str:
    lasted = max(each.began + each.seconds for each in times.asks)
    busy, cores_used = statistics.fmean(times.gauges.gpu_busy), times.gauges.cores_used
    whole = (
        f"{times.room} on {times.machine}: {lasted:.0f} s, the GPU busy {busy:.0f}% of it, {cores_used:.2f} cores used, "
        f"a Caption {_seconds(times.waits)} after its Phrase ended."
    )
    kinds: dict[Kind, list[Ask]] = {}
    for ask in times.asks:
        kinds.setdefault(ask.asked, []).append(ask)
    return "\n".join([whole, *(f"  {kind}: {_told_of(asks)}" for kind, asks in kinds.items())])


def _told_of(asks: Sequence[Ask]) -> str:
    alone = [statistics.median(each.replayed_seconds) for each in asks]
    differ = sum(each.replays_that_differ for each in asks)
    steps: dict[str, list[Step]] = {}
    for step in itertools.chain.from_iterable(each.steps for each in asks):
        steps.setdefault(step.does, []).append(step)
    return "".join(
        [
            f"{len(asks)} asks, {_seconds([each.seconds for each in asks])} in the session, {_seconds(alone)} alone. ",
            f"{differ} replays wrote other words.",
            *(
                f"\n    {does}: {len(taken) / len(asks):.1f} an ask, {_seconds([each.seconds for each in taken])}, "
                f"on the GPU {_seconds([each.on_the_gpu_seconds for each in taken])}"
                for does, taken in steps.items()
            ),
        ]
    )


def _seconds(each: Sequence[float]) -> str:
    return f"{statistics.median(each):.3f} s (most {max(each):.3f})"


class _Replay:
    def __init__(self) -> None:
        self.memories: MutableMapping[RememberedWhileHeld, RememberedWhileHeld] = {}
        self.heard: MutableMapping[int, Heard | None] = {}


@dataclass(frozen=True)
class _Once:
    seconds: float
    words: _Words


class _TimedListener:
    def __init__(self, gpu: TimedGpu, clock: Clock, *, keep: Callable[[_Kept], None]) -> None:
        self._gpu = gpu
        self._clock = clock
        self._keep = keep
        self._numbers = itertools.count()

    @property
    def streaming(self) -> Streaming:
        return self._gpu.listener.streaming

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        listener = self._gpu.listener

        async def again(replay: _Replay) -> _Words:
            afresh = [
                replace(step, so_far=replay.memories.setdefault(step.so_far, RememberedWhileHeld())) for step in steps
            ]
            return _who(await listener.who_talks(afresh))

        sound = sum(len(step.samples) for step in steps) / RATE
        return await self._keeping("who_talks", sound, listener.who_talks(steps), words=_who, again=again)

    async def live(self, talking: Mapping[PhraseId, Stretch]) -> Mapping[PhraseId, HeardLive]:
        listener = self._gpu.listener

        def words(heard: Mapping[PhraseId, HeardLive]) -> _Words:
            return [each.words for each in heard.values()]

        async def again(_replay: _Replay) -> _Words:
            return words(await listener.live(talking))

        sound = sum(stretch.whole.seconds for stretch in talking.values())
        return await self._keeping("live", sound, listener.live(talking), words=words, again=again)

    async def settled(self, clearest_first: Sequence[Stretch]) -> Heard | None:
        listener, number = self._gpu.listener, next(self._numbers)

        def words(heard: Heard | None) -> _Words:
            return [] if heard is None else _hearings(heard.hearings)

        async def again(replay: _Replay) -> _Words:
            replay.heard[number] = await listener.settled(clearest_first)
            return words(replay.heard[number])

        sound = sum(stretch.whole.seconds for stretch in clearest_first)
        heard = await self._keeping("settled", sound, listener.settled(clearest_first), words=words, again=again)
        return None if heard is None else _TimedHeard(heard, number, sound, self)

    async def judged(
        self, heard: Heard, readings: Sequence[str], language: SpokenLanguage, *, number: int, sound: float
    ) -> Sequence[HeardAs]:
        async def again(replay: _Replay) -> _Words:
            once_more = replay.heard[number]
            assert once_more is not None, "what is judged was heard"
            return _hearings(await once_more.judged(readings, language=language))

        return await self._keeping(
            "judged", sound, heard.judged(readings, language=language), words=_hearings, again=again
        )

    async def _keeping[Answer](
        self,
        kind: Kind,
        sound_seconds: float,
        ask: Awaitable[Answer],
        *,
        words: Callable[[Answer], _Words],
        again: _Again,
    ) -> Answer:
        with self._gpu.steps() as steps:
            began = self._clock.now()
            answer = await ask
            seconds = (self._clock.now() - began).total_seconds()
        self._keep(_Kept(kind, began, seconds, sound_seconds, steps, words(answer), again))
        return answer


@dataclass(frozen=True, eq=False)
class _TimedHeard:
    heard: Heard
    number: int
    sound_seconds: float
    listener: _TimedListener

    @property
    def hearings(self) -> Sequence[HeardAs]:
        return self.heard.hearings

    @property
    def voiceprint(self) -> tuple[float, ...]:
        return self.heard.voiceprint

    async def judged(self, readings: Sequence[str], *, language: SpokenLanguage) -> Sequence[HeardAs]:
        return await self.listener.judged(self.heard, readings, language, number=self.number, sound=self.sound_seconds)


def _who(chances: Sequence[torch.Tensor]) -> _Words:
    return ["".join("x" if talks else "." for talks in (each > _TALKS).any(dim=0).tolist()) for each in chances]


def _hearings(hearings: Sequence[HeardAs]) -> _Words:
    return [each.words for each in hearings]


async def _replayed(kept: Sequence[_Kept], clock: Clock) -> list[_Once]:
    replay, each_once = _Replay(), []
    for each in kept:
        began = clock.now()
        words = await each.again(replay)
        each_once.append(_Once((clock.now() - began).total_seconds(), words))
    return each_once
