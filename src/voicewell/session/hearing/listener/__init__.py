from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Protocol, Self

import torch

__all__ = ["RATE", "DiarizerStep", "EndedTurn", "Heard", "Listener", "Piece", "RecordingId", "Streaming", "Stretch"]

RATE = 16_000


@dataclass(frozen=True)
class RecordingId:
    audio_key: str
    number: int


@dataclass(frozen=True)
class Streaming:
    frame_samples: int
    frames_per_step: int
    first_chunk: int
    chunk: int
    reach_back: int

    def step(self, first_frame: int) -> range:
        start = max(0, first_frame * self.frame_samples - self.reach_back)
        return range(start, start + (self.chunk if first_frame else self.first_chunk))

    def seconds(self, frames: int) -> float:
        return frames * self.frame_samples / RATE

    @property
    def closing_silence(self) -> int:
        return max(self.first_chunk, self.chunk)


@dataclass(frozen=True)
class DiarizerStep:
    recording: RecordingId
    samples: torch.Tensor
    first_frame: int
    starts_at: float


@dataclass(frozen=True)
class Piece:
    samples: torch.Tensor
    starts_at: float

    @property
    def seconds(self) -> float:
        return len(self.samples) / RATE

    def within(self, since: float, *, to: float) -> Self:
        first, last = (min(max(0, round((at - self.starts_at) * RATE)), len(self.samples)) for at in (since, to))
        return replace(self, samples=self.samples[first:last], starts_at=self.starts_at + first / RATE)


@dataclass(frozen=True)
class Stretch:
    recording: RecordingId
    whole: Piece
    alone: tuple[Piece, ...]

    def __post_init__(self) -> None:
        assert any(piece.seconds for piece in self.alone), "a Stretch holds sound of whoever it is of"

    @property
    def samples_alone(self) -> torch.Tensor:
        return torch.cat([piece.samples for piece in self.alone])


@dataclass(frozen=True)
class EndedTurn:
    turn: int
    clearest: Stretch
    others: tuple[Stretch, ...]

    @property
    def clearest_last(self) -> tuple[Stretch, ...]:
        return (*self.others, self.clearest)


@dataclass(frozen=True)
class Heard:
    best: str
    others: tuple[str, ...]
    voiceprint: tuple[float, ...]

    @classmethod
    def in_words(cls, *, best_last: Iterable[str], voiceprint: tuple[float, ...]) -> Self | None:
        match [words for words in best_last if words]:
            case [*others, best]:
                return cls(best, tuple(others), voiceprint)
            case _:
                return None


class Listener(Protocol):
    @property
    def streaming(self) -> Streaming: ...

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]: ...

    async def live(self, stretches: Sequence[Stretch]) -> list[Heard | None]: ...

    async def settled(self, turns: Sequence[EndedTurn]) -> list[Heard | None]: ...

    def forget(self, recording: RecordingId) -> None: ...
