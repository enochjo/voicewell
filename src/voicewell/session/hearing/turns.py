from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import torch

from voicewell.session.config import TurnEntries

_FRAMES_A_SECOND = 100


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

    @property
    def open(self) -> Sequence[Talk]:
        return tuple(self._open.values())

    @property
    def unfinished(self) -> Sequence[Talk]:
        return (*self._open.values(), *self._may_carry_on.values())

    def take(self, first_frame: int, chances: torch.Tensor) -> list[Talk]:
        talking = chances > self._entries.talking
        heard_to = first_frame + len(chances)
        ended = [
            talk
            for speaker in range(talking.shape[1])
            for talk in self._ended(
                speaker,
                [first_frame + frame for frame in talking[:, speaker].nonzero()[:, 0].tolist()],
                heard_to=heard_to,
            )
        ]
        self._may_carry_on = {
            speaker: talk
            for speaker, talk in self._may_carry_on.items()
            if _seconds(talk.last, to=heard_to) <= self._entries.carries_on_within_seconds
        }
        return sorted(ended, key=lambda talk: talk.last)

    def _ended(self, speaker: int, frames: Sequence[int], *, heard_to: int) -> Iterator[Talk]:
        for frame in frames:
            if (paused := self._paused(speaker, by=frame)) is not None:
                yield from self._end(speaker, paused)
            talk = Talk(speaker, (self._open.get(speaker) or self._begun(speaker, at=frame)).first, frame + 1)
            self._open[speaker] = talk
            if talk.seconds >= self._entries.longest_seconds:
                yield from self._end(speaker, talk)
        if (paused := self._paused(speaker, by=heard_to)) is not None:
            yield from self._end(speaker, paused)

    def _begun(self, speaker: int, *, at: int) -> Talk:
        before = self._may_carry_on.pop(speaker, None)
        carries_on = (
            before is not None
            and _seconds(before.last, to=at) <= self._entries.carries_on_within_seconds
            and _seconds(before.first, to=at) <= self._entries.carries_on_until_seconds
        )
        return before if before is not None and carries_on else Talk(speaker, at, at)

    def _paused(self, speaker: int, *, by: int) -> Talk | None:
        talk = self._open.get(speaker)
        if talk is None:
            return None
        is_long = talk.seconds >= self._entries.long_seconds
        pause = self._entries.pause_seconds_when_long if is_long else self._entries.pause_seconds
        return talk if _seconds(talk.last, to=by) >= pause else None

    def _end(self, speaker: int, talk: Talk) -> Iterator[Talk]:
        del self._open[speaker]
        self._may_carry_on[speaker] = talk
        if talk.seconds >= self._entries.shortest_seconds:
            yield talk


def _seconds(since: int, *, to: int) -> float:
    return (to - since) / _FRAMES_A_SECOND
