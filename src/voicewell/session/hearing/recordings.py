import itertools
import math
from array import array
from collections import deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace

import torch

from voicewell.session.hearing.recording import PHONES_APART_SECONDS, PhraseKey, Recording, Speech
from voicewell.session.hearing.talk import SHORTEST_SECONDS
from voicewell.session.ids import PhraseId
from voicewell.session.listener import DiarizerStep, RecordingId, Streaming, Stretch

_CLEARER_BY_DECIBELS = 4.0
_HEARD_ALREADY = 0.2
_MOST_RECORDINGS = 3
_SHOWN_AFTER_SECONDS = 0.8


@dataclass(frozen=True)
class CarriesOn:
    after: PhraseId
    pause: float


@dataclass(frozen=True)
class Talking:
    carries_on: CarriesOn | None
    heard: Stretch


@dataclass(frozen=True)
class Ended:
    phrase: PhraseId
    carries_on: CarriesOn | None
    clearest_first: Sequence[Stretch]


@dataclass(frozen=True)
class PhraseGone:
    id: PhraseId
    carried_on: CarriesOn | None


@dataclass(frozen=True)
class _GaveWay:
    said: Speech
    to: frozenset[PhraseKey]


class Recordings:
    def __init__(self, streaming: Streaming) -> None:
        self._streaming = streaming
        self._going: dict[RecordingId, Recording] = {}
        self._ear: Recording | None = None
        self._counted: dict[PhraseKey, Speech] = {}
        self._gave_way: dict[PhraseKey, _GaveWay] = {}
        self._heard_as: dict[PhraseKey, PhraseKey] = {}
        self._numbers: dict[PhraseKey, PhraseId] = {}
        self._to_settle = deque[Ended]()

    @property
    def all_over(self) -> bool:
        return not self._going and not self._to_settle

    def arrived(self, recording: RecordingId, samples: array[int], *, rate: int, at: float) -> None:
        if recording not in self._going:
            self._going[recording] = Recording(recording, rate, streaming=self._streaming)
        self._going[recording].arrived(samples, at=at)

    def leave(self, recording: RecordingId) -> None:
        if recording in self._going:
            self._going[recording].leave()

    def let_go(self) -> None:
        self._ear = None
        for held in (self._going, self._counted, self._gave_way):
            held.clear()

    def next_steps(self) -> list[DiarizerStep]:
        steps = (recording.next_step() for recording in self._going.values())
        return [step for step in steps if step is not None]

    def heard(
        self, steps: Sequence[DiarizerStep], chances: Sequence[torch.Tensor], *, now: float
    ) -> Iterator[PhraseGone]:
        yield from self._choose_the_ear(now)
        heard = [(self._going[step.recording], step, chance) for step, chance in zip(steps, chances, strict=True)]
        for recording, step, chance in sorted(heard, key=lambda each: each[0] is not self._ear):
            for said in recording.ended(step, chance):
                yield from self._ended(said)

    def caught_up_with_the_ear(self, just_heard: Sequence[DiarizerStep]) -> bool:
        ear = self._ear
        return ear is not None and ear.caught_up and any(step.recording == ear.id for step in just_heard)

    def to_show(self, *, is_shown: Callable[[PhraseId], bool]) -> Mapping[PhraseId, Talking]:
        numbered = [(self._number(said.key), said) for said in self._open_on_the_ear]
        return {
            phrase: Talking(self._carries_on(said), said.recording.stretch(said))
            for phrase, said in numbered
            if said.seconds >= (_SHOWN_AFTER_SECONDS if said.after is None else SHORTEST_SECONDS)
            and self._heard_already(said, self._open_on_the_ear) is None
            and all(is_shown(each.phrase) for each in self._to_settle if each.phrase < phrase)
        }

    def next_to_settle(self) -> Ended | None:
        return self._to_settle[0] if self._to_settle else None

    def settled_the_next(self) -> None:
        self._to_settle.popleft()

    def every_step_heard(self, *, now: float) -> Iterator[PhraseGone]:
        for recording in [recording for recording in self._going.values() if recording.left]:
            for said in recording.rest():
                yield from self._ended(said)
            del self._going[recording.id]
            if recording is self._ear:
                self._ear = None
        still_open = {said.key for recording in self._keeping_up(now) for said in recording.open}
        for each in list(self._gave_way.values()):
            if still_open.isdisjoint(each.to):
                yield from self._ended(each.said)
        self._forget_what_every_recording_is_past()

    def _keeping_up(self, now: float) -> Sequence[Recording]:
        return [recording for recording in self._going.values() if recording.keeps_up(now)]

    def _choose_the_ear(self, now: float) -> Iterator[PhraseGone]:
        before, may_be = self._ear, self._keeping_up(now)
        self._ear = before if before in may_be else None
        clearest = max(may_be, key=lambda each: each.clearness.decibels, default=None)
        if clearest is not None and (
            self._ear is None or clearest.clearness.decibels > self._ear.clearness.decibels + _CLEARER_BY_DECIBELS
        ):
            self._ear = clearest
        if before is not None and before is not self._ear:
            yield from (self._gone(said) for said in before.open)

    @property
    def _open_on_the_ear(self) -> Sequence[Speech]:
        return () if self._ear is None else self._ear.open

    def _number(self, key: PhraseKey) -> PhraseId:
        return self._numbers.setdefault(key, PhraseId(len(self._numbers) + 1))

    def _carries_on(self, said: Speech) -> CarriesOn | None:
        if said.after is None:
            return None
        return CarriesOn(self._number(self._heard_as.get(said.after, said.after)), said.pause)

    def _gone(self, said: Speech) -> PhraseGone:
        return PhraseGone(self._number(said.key), self._carries_on(said))

    def _ended(self, said: Speech) -> Iterator[PhraseGone]:
        self._gave_way.pop(said.key, None)
        heard_as = self._heard_already(said, self._open_on_the_ear)
        if heard_as is None:
            self._heard_as.pop(said.key, None)
            self._counted[said.key] = said
            self._gave_way = {key: each for key, each in self._gave_way.items() if said.key not in each.to}
            self._to_settle.append(
                Ended(self._number(said.key), self._carries_on(said), self._through_the_clearest(said))
            )
            return
        self._heard_as[said.key] = heard_as
        if self._heard_already(said, ()) is None:
            self._gave_way[said.key] = _GaveWay(said, frozenset(other.key for other in self._open_on_the_ear))
        yield self._gone(said)

    def _heard_already(self, said: Speech, still_open: Sequence[Speech]) -> PhraseKey | None:
        around = replace(said, since=said.since - PHONES_APART_SECONDS, to=said.to + PHONES_APART_SECONDS)
        near: dict[Recording, list[Speech]] = {}
        for other in (*self._counted.values(), *still_open):
            if other.recording is not said.recording and _shared(other, around):
                near.setdefault(other.recording, []).append(other)
        heard = sum(_seconds_heard(said, recording, phrases) for recording, phrases in near.items())
        if heard <= _HEARD_ALREADY * said.seconds:
            return None
        return max((other for others in near.values() for other in others), key=lambda each: _shared(each, said)).key

    def _through_the_clearest(self, said: Speech) -> Sequence[Stretch]:
        heard = [(said.recording, said.recording.stretch(said))] + [
            (recording, stretch)
            for recording in self._going.values()
            if recording is not said.recording and (stretch := recording.also_heard(said)) is not None
        ]
        clearest_first = sorted(heard, key=lambda each: -each[0].clearness.of(each[1].voice))
        return [stretch for _, stretch in clearest_first[:_MOST_RECORDINGS]]

    def _forget_what_every_recording_is_past(self) -> None:
        since = min((recording.past for recording in self._going.values()), default=math.inf)
        self._counted = {key: said for key, said in self._counted.items() if said.to >= since - PHONES_APART_SECONDS}
        for recording in self._going.values():
            recording.forget_before(since)


def _seconds_heard(said: Speech, recording: Recording, phrases: Sequence[Speech]) -> float:
    if (late := recording.late(said)) is not None:
        return sum(_shared(said.later_by(late), phrase) for phrase in phrases)
    return sum(_shared(said, one, other) for one, other in itertools.combinations(phrases, 2))


def _shared(*said: Speech) -> float:
    return max(0.0, min(each.to for each in said) - max(each.since for each in said))
