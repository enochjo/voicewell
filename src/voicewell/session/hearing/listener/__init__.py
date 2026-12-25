from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple, Protocol

import torch

__all__ = [
    "DiarizerChances",
    "Guess",
    "Guesses",
    "Heard",
    "Listener",
    "SpeakerTurn",
    "Trip",
    "Voiceprint",
    "Window",
]


@dataclass(frozen=True)
class Window:
    phone: str
    samples: torch.Tensor
    starts_at: float
    diarizer_owed: int
    beat: int
    place: int


class Guess(NamedTuple):
    spelling: str
    score: float


@dataclass(frozen=True)
class Guesses:
    start: float
    end: float
    likeliest: tuple[Guess, ...]


@dataclass(frozen=True)
class Voiceprint:
    values: tuple[float, ...]


@dataclass(frozen=True)
class SpeakerTurn:
    speaker: int
    start: float
    end: float
    voiceprint: Voiceprint


@dataclass(frozen=True)
class DiarizerChances:
    start: float
    end: float
    frames: tuple[tuple[float, ...], ...]


@dataclass(frozen=True)
class Heard:
    phone: str
    guesses: tuple[Guesses, ...]
    turns: tuple[SpeakerTurn, ...]
    chances: tuple[DiarizerChances, ...]


@dataclass(frozen=True)
class Spent:
    trip: float
    preparing: float
    gpu: float
    transcribing: float
    reading_out: float
    cores_offered: int
    cpu_busy: float
    gpu_busy: float

    def logged(self) -> dict[str, float]:
        return {
            "trip": self.trip,
            "preparing": self.preparing,
            "gpu": self.gpu,
            "transcribing": self.transcribing,
            "reading_out": self.reading_out,
            "cores_offered": self.cores_offered,
            "cpu_busy": self.cpu_busy,
            "gpu_busy": self.gpu_busy,
        }


@dataclass(frozen=True)
class Trip:
    heard: list[Heard]
    spent: Spent | None


class Listener(Protocol):
    builds: tuple[str, ...]

    async def hear(self, windows: Sequence[Window]) -> Trip: ...
