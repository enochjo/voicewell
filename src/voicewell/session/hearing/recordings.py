import itertools
import math
from array import array
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

import torch

from voicewell.session.hearing.recording import PHONES_APART_SECONDS, Recording, Speech, TurnKey
from voicewell.session.listener import DiarizerStep, RecordingId, Streaming, Stretch

_CLEARER_BY_DECIBELS = 4.0
_HEARD_ALREADY = 0.2
_MOST_RECORDINGS = 3
_SHOWN_AFTER_SECONDS = 0.8


@dataclass(frozen=True)
class StillTalking:
    turn: int
    sound: Stretch


@dataclass(frozen=True)
class Ended:
    turn: int
    clearest_first: Sequence[Stretch]


@dataclass(frozen=True)
class TurnGone:
    id: int


@dataclass(frozen=True)
class _GaveWay:
    said: Speech
    to: frozenset[TurnKey]


class Recordings:
    def __init__(self, streaming: Streaming) -> None:
        self._streaming = streaming
        self._going: dict[RecordingId, Recording] = {}
        self._ear: Recording | None = None
        self._counted: dict[TurnKey, Speech] = {}
        self._gave_way: dict[TurnKey, _GaveWay] = {}
        self._numbers: dict[TurnKey, int] = {}

    @property
    def all_over(self) -> bool:
        return not self._going

    def arrived(self, recording: RecordingId, samples: array[int], *, rate: int, at: float) -> None:
        if recording not in self._going:
            self._going[recording] = Recording(recording, rate, streaming=self._streaming)
        self._going[recording].arrived(samples, at=at)

    def leave(self, recording: RecordingId) -> None:
        if recording in self._going:
            self._going[recording].leave()

    def next_steps(self) -> list[DiarizerStep]:
        steps = (recording.next_step() for recording in self._going.values())
        return [step for step in steps if step is not None]

    def heard(
        self, steps: Sequence[DiarizerStep], chances: Sequence[torch.Tensor], *, now: float
    ) -> Iterator[Ended | TurnGone]:
        yield from self._choose_the_ear(now)
        heard = [(self._going[step.recording], step, chance) for step, chance in zip(steps, chances, strict=True)]
        for recording, step, chance in sorted(heard, key=lambda each: each[0] is not self._ear):
            for said in recording.ended(step, chance):
                yield self._ended(said)

    def still_talking(self) -> list[StillTalking]:
        numbered = [(self._number(said), said) for said in self._open_on_the_ear]
        return [
            StillTalking(turn, said.recording.stretch(said))
            for turn, said in numbered
            if said.seconds >= _SHOWN_AFTER_SECONDS and self._counts(said)
        ]

    def every_step_heard(self, *, now: float) -> Iterator[Ended | TurnGone]:
        for recording in [recording for recording in self._going.values() if recording.left]:
            for said in recording.rest():
                yield self._ended(said)
            del self._going[recording.id]
            if recording is self._ear:
                self._ear = None
        still_open = {said.turn for recording in self._keeping_up(now) for said in recording.open}
        for each in list(self._gave_way.values()):
            if still_open.isdisjoint(each.to):
                yield self._ended(each.said)
        self._forget_what_every_recording_is_past()

    def _keeping_up(self, now: float) -> Sequence[Recording]:
        return [recording for recording in self._going.values() if recording.keeps_up(now)]

    def _choose_the_ear(self, now: float) -> Iterator[TurnGone]:
        before, may_be = self._ear, self._keeping_up(now)
        self._ear = before if before in may_be else None
        clearest = max(may_be, key=lambda each: each.clearness.decibels, default=None)
        if clearest is not None and (
            self._ear is None or clearest.clearness.decibels > self._ear.clearness.decibels + _CLEARER_BY_DECIBELS
        ):
            self._ear = clearest
        if before is not None and before is not self._ear:
            yield from (TurnGone(self._number(said)) for said in before.open if said.turn not in self._counted)

    @property
    def _open_on_the_ear(self) -> Sequence[Speech]:
        return () if self._ear is None else self._ear.open

    def _number(self, said: Speech) -> int:
        return self._numbers.setdefault(said.turn, len(self._numbers) + 1)

    def _ended(self, said: Speech) -> Ended | TurnGone:
        turn, counts = self._number(said), self._counts(said)
        self._gave_way.pop(said.turn, None)
        if counts:
            self._counted[said.turn] = said
            self._gave_way = {key: each for key, each in self._gave_way.items() if said.turn not in each.to}
            return Ended(turn, self._through_the_clearest(said))
        if not self._heard_already(said, ()):
            self._gave_way[said.turn] = _GaveWay(said, frozenset(other.turn for other in self._open_on_the_ear))
        return TurnGone(turn)

    def _counts(self, said: Speech) -> bool:
        return said.turn in self._counted or not self._heard_already(said, self._open_on_the_ear)

    def _heard_already(self, said: Speech, still_open: Sequence[Speech]) -> bool:
        around = replace(said, since=said.since - PHONES_APART_SECONDS, to=said.to + PHONES_APART_SECONDS)
        near: dict[Recording, list[Speech]] = {}
        for other in (*self._counted.values(), *still_open):
            if other.recording is not said.recording and _shared(other, around):
                near.setdefault(other.recording, []).append(other)
        heard = sum(_seconds_heard(said, recording, turns) for recording, turns in near.items())
        return heard > _HEARD_ALREADY * said.seconds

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
        self._counted = {turn: said for turn, said in self._counted.items() if said.to >= since - PHONES_APART_SECONDS}
        for recording in self._going.values():
            recording.forget_before(since)


def _seconds_heard(said: Speech, recording: Recording, turns: Sequence[Speech]) -> float:
    if (late := recording.late(said)) is not None:
        return sum(_shared(said.later_by(late), turn) for turn in turns)
    return sum(_shared(said, one, other) for one, other in itertools.combinations(turns, 2))


def _shared(*said: Speech) -> float:
    return max(0.0, min(each.to for each in said) - max(each.since for each in said))
