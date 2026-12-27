from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import torch

__all__ = ["DiarizerStep", "Heard", "Listener", "Streaming", "Stretch"]


@dataclass(frozen=True)
class Streaming:
    frame_samples: int
    frames_per_step: int
    first_chunk: int
    chunk: int
    reach_back: int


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
    starts_at: float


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
