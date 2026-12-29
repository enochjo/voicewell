import itertools
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import replace

import torch

from voicewell.session.hearing.talk_life import (
    FallsSilent,
    IsHeard,
    SilentTooLong,
    Talk,
    TalkHappening,
    TalkNow,
    after,
    is_open,
    talk_in,
)
from voicewell.session.listener import Streaming

_TALKING = 0.5
_WHO_TALKS_ALREADY_GAINS = 1.5
_SHORTEST_SECONDS = 0.15
_PAUSE_SECONDS = 0.3
_LONGEST_SECONDS = 14.0
_CARRIES_ON_WITHIN_SECONDS = 1.5
_CARRIES_ON_UNTIL_SECONDS = 9.0

OVER_WITHIN_SECONDS = _LONGEST_SECONDS + _PAUSE_SECONDS


class TurnsInARecording:
    def __init__(self, streaming: Streaming) -> None:
        self._streaming = streaming
        self._talks: dict[int, TalkNow] = {}
        self._talked: Mapping[int, frozenset[int]] = {}

    @property
    def open(self) -> Sequence[Talk]:
        talks = [talk for now in self._talks.values() if is_open(now) and (talk := talk_in(now)) is not None]
        return sorted(talks, key=lambda talk: talk.first)

    @property
    def unfinished(self) -> Sequence[Talk]:
        return [talk for now in self._talks.values() if (talk := talk_in(now)) is not None]

    def take(self, first_frame: int, chances: torch.Tensor) -> list[Talk]:
        talking = [
            [first_frame + frame for frame in frames.nonzero()[:, 0].tolist()]
            for frames in _talks(chances, already=[talk.speaker for talk in self.open]).T
        ]
        heard_to = first_frame + len(chances)
        self._talked = {
            speaker: self._talked.get(speaker, frozenset()).union(frames) for speaker, frames in enumerate(talking)
        }
        ended = [
            talk for speaker, frames in enumerate(talking) for talk in self._ended(speaker, frames, heard_to=heard_to)
        ]
        for talk in self.unfinished:
            if self._seconds(talk.last, to=heard_to) > _CARRIES_ON_WITHIN_SECONDS:
                self._forget(talk)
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
                parts.append(Talk(talk.speaker, first=frame, last=frame + 1))
        return tuple(parts)

    def rest(self) -> list[Talk]:
        return [each for talk in self.open for each in self._end(talk)]

    def _ended(self, speaker: int, frames: Sequence[int], *, heard_to: int) -> Iterator[Talk]:
        for frame in frames:
            talk = self._open_talk(speaker)
            if talk is not None and (self._paused(talk, by=frame) or self._answered(talk, by=frame)):
                yield from self._end(talk)
            before = next((talk for talk in self.unfinished if talk.speaker == speaker), None)
            if before is not None and not self._may_carry_on(before, at=frame):
                self._forget(before)
            self._happens(speaker, IsHeard(speaker, at=frame))
            talk = self._open_talk(speaker)
            if talk is not None and self._lasts(talk) >= _LONGEST_SECONDS:
                yield from self._end(talk)
        talk = self._open_talk(speaker)
        if talk is not None and self._paused(talk, by=heard_to):
            yield from self._end(talk)

    def _forget(self, talk: Talk) -> None:
        self._happens(talk.speaker, SilentTooLong())

    def _happens(self, speaker: int, happened: TalkHappening) -> None:
        now = after(self._talks.get(speaker), happened)
        if now is None:
            self._talks.pop(speaker, None)
        else:
            self._talks[speaker] = now

    def _open_talk(self, speaker: int) -> Talk | None:
        return next((talk for talk in self.open if talk.speaker == speaker), None)

    def _may_carry_on(self, before: Talk, *, at: int) -> bool:
        return (
            self._seconds(before.last, to=at) <= _CARRIES_ON_WITHIN_SECONDS
            and self._seconds(before.first, to=at) <= _CARRIES_ON_UNTIL_SECONDS
            and not self._answered(before, by=at)
        )

    def _paused(self, talk: Talk, *, by: int) -> bool:
        return self._seconds(talk.last, to=by) >= _PAUSE_SECONDS

    def _answered(self, talk: Talk, *, by: int) -> bool:
        since = range(talk.last, by)
        return any(
            self._streaming.seconds(len(frames.intersection(since))) >= _SHORTEST_SECONDS
            for speaker, frames in self._talked.items()
            if speaker != talk.speaker
        )

    def _end(self, talk: Talk) -> Iterator[Talk]:
        self._happens(talk.speaker, FallsSilent())
        if self._lasts(talk) >= _SHORTEST_SECONDS:
            yield talk

    def _lasts(self, talk: Talk) -> float:
        return self._seconds(talk.first, to=talk.last)

    def _seconds(self, since: int, *, to: int) -> float:
        return self._streaming.seconds(to - since)


def _talks(chances: torch.Tensor, *, already: Collection[int]) -> torch.Tensor:
    talks = chances > _TALKING
    somebody = (1 - (1 - chances).prod(dim=1)) > _TALKING
    unsure_who = (somebody & ~talks.any(dim=1)).tolist()
    for unsure, frames in itertools.groupby(range(len(chances)), key=unsure_who.__getitem__):
        if unsure:
            together = list(frames)
            likely = chances[together].sum(dim=0)
            likely[[*already, *talks[: together[0]].any(dim=0).nonzero()[:, 0].tolist()]] *= _WHO_TALKS_ALREADY_GAINS
            talks[together, int(likely.argmax())] = True
    return talks
