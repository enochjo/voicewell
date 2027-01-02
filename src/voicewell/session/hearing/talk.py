import itertools
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Protocol

import torch

from voicewell.session.listener import LONGEST_STRETCH_SECONDS, SOMEONE_TALKS, Streaming

_WHO_TALKS_ALREADY_GAINS = 1.5
SHORTEST_SECONDS = 0.15
_PAUSE_SECONDS = 0.3
AROUND_A_PHRASE_SECONDS = 0.2
_LONGEST_SECONDS = LONGEST_STRETCH_SECONDS - _PAUSE_SECONDS - AROUND_A_PHRASE_SECONDS
_CUT_WITHIN_THE_LAST_SECONDS = 4.0
_CARRIES_ON_WITHIN_SECONDS = 1.5

OVER_WITHIN_SECONDS = _LONGEST_SECONDS + _PAUSE_SECONDS


@dataclass(frozen=True)
class Talk:
    speaker: int
    first: int
    last: int
    after: "Talk | None"
    is_cut: bool


class Quietest(Protocol):
    def __call__(self, first: int, *, last: int) -> int: ...


class PhrasesInARecording:
    def __init__(self, streaming: Streaming, *, quietest: Quietest) -> None:
        self._streaming = streaming
        self._quietest = quietest
        self._open: dict[int, Talk] = {}
        self._before: dict[int, Talk] = {}
        self._talked: Mapping[int, frozenset[int]] = {}

    @property
    def open(self) -> Sequence[Talk]:
        return tuple(self._open.values())

    def take(self, first_frame: int, chances: torch.Tensor) -> list[Talk]:
        talking = [
            [first_frame + frame for frame in frames.nonzero()[:, 0].tolist()]
            for frames in _talks(chances, already=self._open).T
        ]
        heard_to = first_frame + len(chances)
        self._talked = {
            speaker: self._talked.get(speaker, frozenset()).union(frames) for speaker, frames in enumerate(talking)
        }
        ended = [
            talk for speaker, frames in enumerate(talking) for talk in self._ended(speaker, frames, heard_to=heard_to)
        ]
        self._before = {
            speaker: talk
            for speaker, talk in self._before.items()
            if self._seconds(talk.last, to=heard_to) <= _CARRIES_ON_WITHIN_SECONDS
        }
        since = min([heard_to, *(talk.first for talk in (*self.open, *self._before.values()))])
        self._talked = {
            speaker: frozenset(frame for frame in frames if frame >= since) for speaker, frames in self._talked.items()
        }
        return sorted(ended, key=lambda talk: talk.last)

    def alone(self, talk: Talk) -> tuple[tuple[int, int], ...]:
        others = frozenset[int]().union(
            *(frames for speaker, frames in self._talked.items() if speaker != talk.speaker)
        )
        parts: list[tuple[int, int]] = []
        for frame in range(talk.first, talk.last):
            if frame in others:
                continue
            if parts and parts[-1][1] == frame:
                parts[-1] = (parts[-1][0], frame + 1)
            else:
                parts.append((frame, frame + 1))
        return tuple(parts)

    def cut(self, speaker: int, *, at: int) -> list[Talk]:
        talk = self._open[speaker]
        ended = self._end(replace(talk, last=at, is_cut=True))
        self._open[speaker] = Talk(speaker, at, talk.last, self._before.get(speaker), is_cut=False)
        return ended

    def _ended(self, speaker: int, frames: Sequence[int], *, heard_to: int) -> list[Talk]:
        ended = list[Talk]()
        for frame in frames:
            talk = self._open.get(speaker)
            if talk is not None and (self._paused(talk, by=frame) or self._answered(talk, by=frame)):
                ended += self._end(talk)
            talk = replace(self._open.get(speaker) or self._begun(speaker, at=frame), last=frame + 1)
            self._open[speaker] = talk
            if self._lasts(talk) >= _LONGEST_SECONDS:
                ended += self.cut(speaker, at=self._quietest_lately(talk))
        talk = self._open.get(speaker)
        if talk is not None and self._paused(talk, by=heard_to):
            ended += self._end(talk)
        return ended

    def _begun(self, speaker: int, *, at: int) -> Talk:
        before = self._before.get(speaker)
        carries_on = (
            before is not None
            and self._seconds(before.last, to=at) <= _CARRIES_ON_WITHIN_SECONDS
            and not self._answered(before, by=at)
        )
        return Talk(speaker, at, at, before if carries_on else None, is_cut=False)

    def _quietest_lately(self, talk: Talk) -> int:
        since = talk.last - round((talk.last - talk.first) * _CUT_WITHIN_THE_LAST_SECONDS / self._lasts(talk))
        return self._quietest(since, last=talk.last)

    def _paused(self, talk: Talk, *, by: int) -> bool:
        return self._seconds(talk.last, to=by) >= _PAUSE_SECONDS

    def _answered(self, talk: Talk, *, by: int) -> bool:
        since = range(talk.last, by)
        return any(
            self._streaming.seconds(len(frames.intersection(since))) >= SHORTEST_SECONDS
            for speaker, frames in self._talked.items()
            if speaker != talk.speaker
        )

    def _end(self, talk: Talk) -> list[Talk]:
        del self._open[talk.speaker]
        if self._lasts(talk) < SHORTEST_SECONDS:
            return []
        self._before[talk.speaker] = replace(talk, after=None)
        return [talk]

    def _lasts(self, talk: Talk) -> float:
        return self._seconds(talk.first, to=talk.last)

    def _seconds(self, since: int, *, to: int) -> float:
        return self._streaming.seconds(to - since)


def _talks(chances: torch.Tensor, *, already: Collection[int]) -> torch.Tensor:
    talks = chances > SOMEONE_TALKS
    somebody = (1 - (1 - chances).prod(dim=1)) > SOMEONE_TALKS
    unsure_who = (somebody & ~talks.any(dim=1)).tolist()
    for unsure, frames in itertools.groupby(range(len(chances)), key=unsure_who.__getitem__):
        if unsure:
            together = list(frames)
            likely = chances[together].sum(dim=0)
            likely[[*already, *talks[: together[0]].any(dim=0).nonzero()[:, 0].tolist()]] *= _WHO_TALKS_ALREADY_GAINS
            talks[together, int(likely.argmax())] = True
    return talks
