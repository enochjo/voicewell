import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol, Self

import torch

from voicewell.session.ids import AudioKey
from voicewell.shared.languages import SPEAKABLE, SpokenLanguage, may_be_heard
from voicewell.shared.voiceprints import RATE

__all__ = [
    "HOPELESSLY_WORSE",
    "RATE",
    "TELLS_WHO_SECONDS",
    "DiarizerStep",
    "Heard",
    "HeardAs",
    "Listener",
    "ModelsDontFit",
    "Piece",
    "RecordingId",
    "RememberedWhileHeld",
    "Streaming",
    "Stretch",
    "Word",
    "as_heard",
]

HOPELESSLY_WORSE = 100.0
TELLS_WHO_SECONDS = 4.0
_TELLS_A_VOICE_SECONDS = 0.4


@dataclass(frozen=True)
class RecordingId:
    audio_key: AudioKey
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

    def frames(self, seconds: float) -> int:
        return round(seconds / self.seconds(1))

    @property
    def frames_ahead(self) -> int:
        return self.step(self.frames_per_step).stop // self.frame_samples - 2 * self.frames_per_step

    @property
    def closing_silence(self) -> int:
        return max(self.first_chunk, self.chunk)


class RememberedWhileHeld:
    pass


@dataclass(frozen=True)
class DiarizerStep:
    recording: RecordingId
    samples: torch.Tensor
    first_frame: int
    starts_at: float
    so_far: RememberedWhileHeld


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
    around: Piece

    def __post_init__(self) -> None:
        assert self.whole.seconds, "a Stretch holds sound"

    @property
    def seconds_alone(self) -> float:
        return sum(piece.seconds for piece in self.alone)

    @property
    def tells_the_voice(self) -> Sequence[Piece]:
        return self.alone if self.seconds_alone >= _TELLS_A_VOICE_SECONDS else (self.whole,)

    @property
    def voice(self) -> torch.Tensor:
        return torch.cat([piece.samples for piece in self.tells_the_voice])


@dataclass(frozen=True)
class Word:
    letters: str
    starts: tuple[float, ...]
    end: float

    def __post_init__(self) -> None:
        assert len(self.starts) == len(self.letters), "each letter has its time"

    def later_by(self, seconds: float) -> Self:
        return replace(self, starts=tuple(start + seconds for start in self.starts), end=self.end + seconds)

    def until(self, time: float) -> Self:
        before = sum(start < time for start in self.starts)
        return replace(self, letters=self.letters[:before], starts=self.starts[:before], end=min(self.end, time))

    def since(self, time: float) -> Self:
        before = sum(start < time for start in self.starts)
        return replace(self, letters=self.letters[before:], starts=self.starts[before:])


@dataclass(frozen=True)
class HeardAs:
    language: SpokenLanguage
    words: str
    fit: float


class Heard(Protocol):
    @property
    def hearings(self) -> Sequence[HeardAs]: ...

    @property
    def voiceprint(self) -> tuple[float, ...]: ...

    async def judged(self, readings: Sequence[str], *, language: SpokenLanguage) -> Sequence[HeardAs]: ...


class ModelsDontFit(Exception):
    pass


class Listener(Protocol):
    @property
    def streaming(self) -> Streaming: ...

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]: ...

    async def words(self, sounds: Sequence[Stretch]) -> Sequence[Sequence[Word]]: ...

    async def voiceprints(self, voices: Sequence[Stretch]) -> Sequence[tuple[float, ...]]: ...

    async def settled(self, clearest_first: Sequence[Stretch]) -> Heard | None: ...


def as_heard(words: str) -> str:
    plain = words.lower().replace("\u200b", "").replace("\u2019", "'")
    kept = (letter if letter == "'" or unicodedata.category(letter)[0] in "LMN" else " " for letter in plain)
    return " ".join(
        "".join(letter if may_be_heard(letter, languages=SPEAKABLE) else _unaccented(letter) for letter in kept).split()
    )


def _unaccented(letter: str) -> str:
    return unicodedata.normalize("NFD", letter)[0]
