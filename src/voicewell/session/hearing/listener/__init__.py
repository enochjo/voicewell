from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import torch

__all__ = ["RATE", "DiarizerStep", "Heard", "Listener", "Streaming", "Stretch"]

RATE = 16_000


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
    phone: str
    samples: torch.Tensor
    first_frame: int
    starts_at: float


@dataclass(frozen=True)
class Stretch:
    turn: int
    phone: str
    samples: torch.Tensor
    alone: tuple[tuple[int, int], ...]
    starts_at: float

    @property
    def samples_alone(self) -> torch.Tensor:
        return torch.cat([self.samples[start:end] for start, end in self.alone])


@dataclass(frozen=True)
class Heard:
    words: str
    other_hearings: tuple[str, ...]
    voiceprint: tuple[float, ...]


class Listener(Protocol):
    @property
    def streaming(self) -> Streaming: ...

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]: ...

    async def live(self, stretches: Sequence[Stretch]) -> list[Heard]: ...

    async def settled(self, turns: Sequence[Sequence[Stretch]]) -> list[Heard]: ...

    def forget(self, phone: str) -> None: ...
