from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace

import torch

from voicewell.session.config import TurnEntries
from voicewell.session.hearing.build import DIARIZER_FRAME_SAMPLES, RATE


@dataclass(frozen=True)
class Talk:
    speaker: int
    first: int
    last: int

    @property
    def seconds(self) -> float:
        return _seconds(self.first, to=self.last)


class TurnsOnAPhone:
    def __init__(self, entries: TurnEntries) -> None:
        self._entries = entries
        self._open: dict[int, Talk] = {}
        self._may_carry_on: dict[int, Talk] = {}
        self._talked: Mapping[int, frozenset[int]] = {}

    @property
    def open(self) -> Sequence[Talk]:
        return tuple(self._open.values())

    @property
    def unfinished(self) -> Sequence[Talk]:
        return (*self._open.values(), *self._may_carry_on.values())

    def take(self, first_frame: int, chances: torch.Tensor) -> list[Talk]:
        talking = [
            [first_frame + frame for frame in frames.nonzero()[:, 0].tolist()]
            for frames in (chances > self._entries.talking).T
        ]
        heard_to = first_frame + len(chances)
        self._talked = {
            speaker: self._talked.get(speaker, frozenset()).union(frames) for speaker, frames in enumerate(talking)
        }
        ended = [
            talk for speaker, frames in enumerate(talking) for talk in self._ended(speaker, frames, heard_to=heard_to)
        ]
        self._may_carry_on = {
            speaker: talk
            for speaker, talk in self._may_carry_on.items()
            if _seconds(talk.last, to=heard_to) <= self._entries.carries_on_within_seconds
        }
        since = min((talk.first for talk in self.unfinished), default=heard_to)
        self._talked = {
            speaker: frozenset(frame for frame in frames if frame >= since) for speaker, frames in self._talked.items()
        }
        return sorted(ended, key=lambda talk: talk.last)

    def alone(self, talk: Talk) -> tuple[Talk, ...]:
        others = frozenset[int]().union(
            *(frames for speaker, frames in self._talked.items() if speaker != talk.speaker)
        )
        parts: list[Talk] = []
        for frame in range(talk.first, talk.last):
            if frame in others:
                continue
            if parts and parts[-1].last == frame:
                parts[-1] = replace(parts[-1], last=frame + 1)
            else:
                parts.append(Talk(talk.speaker, frame, frame + 1))
        return tuple(parts)

    def rest(self) -> list[Talk]:
        return [each for talk in self.open for each in self._end(talk)]

    def _ended(self, speaker: int, frames: Sequence[int], *, heard_to: int) -> Iterator[Talk]:
        for frame in frames:
            talk = self._open.get(speaker)
            if talk is not None and (self._paused(talk, by=frame) or self._answered(talk, by=frame)):
                yield from self._end(talk)
            talk = Talk(speaker, (self._open.get(speaker) or self._begun(speaker, at=frame)).first, frame + 1)
            self._open[speaker] = talk
            if talk.seconds >= self._entries.longest_seconds:
                yield from self._end(talk)
        talk = self._open.get(speaker)
        if talk is not None and self._paused(talk, by=heard_to):
            yield from self._end(talk)

    def _begun(self, speaker: int, *, at: int) -> Talk:
        before = self._may_carry_on.pop(speaker, None)
        carries_on = (
            before is not None
            and _seconds(before.last, to=at) <= self._entries.carries_on_within_seconds
            and _seconds(before.first, to=at) <= self._entries.carries_on_until_seconds
            and not self._answered(before, by=at)
        )
        return before if before is not None and carries_on else Talk(speaker, at, at)

    def _paused(self, talk: Talk, *, by: int) -> bool:
        is_long = talk.seconds >= self._entries.long_seconds
        pause = self._entries.pause_seconds_when_long if is_long else self._entries.pause_seconds
        return _seconds(talk.last, to=by) >= pause

    def _answered(self, talk: Talk, *, by: int) -> bool:
        since = range(talk.last, by)
        return any(
            _seconds(0, to=len(frames.intersection(since))) >= self._entries.shortest_seconds
            for speaker, frames in self._talked.items()
            if speaker != talk.speaker
        )

    def _end(self, talk: Talk) -> Iterator[Talk]:
        del self._open[talk.speaker]
        self._may_carry_on[talk.speaker] = talk
        if talk.seconds >= self._entries.shortest_seconds:
            yield talk


def _seconds(since: int, *, to: int) -> float:
    return (to - since) * DIARIZER_FRAME_SAMPLES / RATE
