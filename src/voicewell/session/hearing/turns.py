from collections.abc import Sequence
from dataclasses import dataclass

import torch

from voicewell.session.config import TurnEntries

_FRAMES_A_SECOND = 100


@dataclass(frozen=True)
class Talk:
    first: int
    last: int


@dataclass
class _Open:
    first: int
    last: int


class TurnsOnAPhone:
    def __init__(self, entries: TurnEntries) -> None:
        self._entries = entries
        self._open: dict[int, _Open] = {}

    @property
    def open(self) -> Sequence[Talk]:
        return [Talk(each.first, each.last) for each in self._open.values()]

    def take(self, first_frame: int, chances: torch.Tensor) -> list[Talk]:
        ended: list[Talk] = []
        talking = chances > self._entries.talking
        for speaker in range(talking.shape[1]):
            for frame in talking[:, speaker].nonzero()[:, 0].tolist():
                self._talks(speaker, first_frame + frame, ended)
            self._end_if_paused(speaker, first_frame + len(chances), ended)
        return sorted(ended, key=lambda talk: talk.last)

    def _talks(self, speaker: int, frame: int, ended: list[Talk]) -> None:
        self._end_if_paused(speaker, frame, ended)
        turn = self._open.setdefault(speaker, _Open(frame, frame))
        turn.last = frame + 1
        if turn.last - turn.first >= self._entries.longest_seconds * _FRAMES_A_SECOND:
            self._end(speaker, ended)

    def _end_if_paused(self, speaker: int, frame: int, ended: list[Talk]) -> None:
        turn = self._open.get(speaker)
        if turn is None:
            return
        is_long = turn.last - turn.first >= self._entries.long_seconds * _FRAMES_A_SECOND
        pause = self._entries.pause_seconds_when_long if is_long else self._entries.pause_seconds
        if frame - turn.last >= pause * _FRAMES_A_SECOND:
            self._end(speaker, ended)

    def _end(self, speaker: int, ended: list[Talk]) -> None:
        turn = self._open.pop(speaker)
        if turn.last - turn.first >= self._entries.shortest_seconds * _FRAMES_A_SECOND:
            ended.append(Talk(turn.first, turn.last))
