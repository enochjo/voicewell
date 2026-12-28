from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace

import torch

from voicewell.session.hearing.listener import Streaming

_TALKING = 0.5
_SHORTEST_SECONDS = 0.25
_PAUSE_SECONDS = 0.6
_LONG_SECONDS = 6.0
_PAUSE_SECONDS_WHEN_LONG = 0.3
_LONGEST_SECONDS = 14.0
_CARRIES_ON_WITHIN_SECONDS = 1.5
_CARRIES_ON_UNTIL_SECONDS = 9.0

OVER_WITHIN_SECONDS = _LONGEST_SECONDS + max(_PAUSE_SECONDS, _PAUSE_SECONDS_WHEN_LONG)


@dataclass(frozen=True)
class Talk:
    speaker: int
    first: int
    last: int


class TurnsInARecording:
    def __init__(self, streaming: Streaming) -> None:
        self._streaming = streaming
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
            [first_frame + frame for frame in frames.nonzero()[:, 0].tolist()] for frames in (chances > _TALKING).T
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
            if self._seconds(talk.last, to=heard_to) <= _CARRIES_ON_WITHIN_SECONDS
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
            if self._lasts(talk) >= _LONGEST_SECONDS:
                yield from self._end(talk)
        talk = self._open.get(speaker)
        if talk is not None and self._paused(talk, by=heard_to):
            yield from self._end(talk)

    def _begun(self, speaker: int, *, at: int) -> Talk:
        before = self._may_carry_on.pop(speaker, None)
        carries_on = (
            before is not None
            and self._seconds(before.last, to=at) <= _CARRIES_ON_WITHIN_SECONDS
            and self._seconds(before.first, to=at) <= _CARRIES_ON_UNTIL_SECONDS
            and not self._answered(before, by=at)
        )
        return before if before is not None and carries_on else Talk(speaker, at, at)

    def _paused(self, talk: Talk, *, by: int) -> bool:
        is_long = self._lasts(talk) >= _LONG_SECONDS
        pause = _PAUSE_SECONDS_WHEN_LONG if is_long else _PAUSE_SECONDS
        return self._seconds(talk.last, to=by) >= pause

    def _answered(self, talk: Talk, *, by: int) -> bool:
        since = range(talk.last, by)
        return any(
            self._streaming.seconds(len(frames.intersection(since))) >= _SHORTEST_SECONDS
            for speaker, frames in self._talked.items()
            if speaker != talk.speaker
        )

    def _end(self, talk: Talk) -> Iterator[Talk]:
        del self._open[talk.speaker]
        self._may_carry_on[talk.speaker] = talk
        if self._lasts(talk) >= _SHORTEST_SECONDS:
            yield talk

    def _lasts(self, talk: Talk) -> float:
        return self._seconds(talk.first, to=talk.last)

    def _seconds(self, since: int, *, to: int) -> float:
        return self._streaming.seconds(to - since)
