import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Protocol, Self

import torch

from voicewell.session.ids import AudioKey, PhraseId
from voicewell.session.messages import Part, Words, marked, plain
from voicewell.shared.languages import SPEAKABLE, SpokenLanguage, may_be_heard
from voicewell.shared.voiceprints import RATE

__all__ = [
    "HOPELESSLY_WORSE",
    "LONGEST_STRETCH_SECONDS",
    "MAY_END_A_WORD",
    "RATE",
    "SOMEONE_TALKS",
    "DiarizerStep",
    "Heard",
    "HeardAs",
    "HeardLive",
    "Listener",
    "ModelsDontFit",
    "Piece",
    "RecordingId",
    "RememberedWhileHeld",
    "Streaming",
    "Stretch",
    "as_heard",
    "letters",
    "spelled_as",
]

HOPELESSLY_WORSE = 100.0
LONGEST_STRETCH_SECONDS = 7.5
SOMEONE_TALKS = 0.5
_TELLS_A_VOICE_SECONDS = 0.4
_KHMER_LETTER = r"\u1780-\u17b3"
MAY_END_A_WORD = re.compile(
    rf"[{_KHMER_LETTER}](?:\u17d2[{_KHMER_LETTER}]|[^\s{_KHMER_LETTER}])*|[^\s{_KHMER_LETTER}]+"
)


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
class HeardLive:
    words: str
    voiceprint: tuple[float, ...]


@dataclass(frozen=True)
class HeardAs:
    language: SpokenLanguage
    says: Words
    fit: float

    @property
    def words(self) -> str:
        return plain(self.says)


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

    async def live(self, talking: Mapping[PhraseId, Stretch]) -> Mapping[PhraseId, HeardLive]: ...

    async def settled(self, clearest_first: Sequence[Stretch]) -> Heard | None: ...


def as_heard(words: str) -> str:
    plain = words.lower().replace("\u200b", "").replace("\u2019", "'")
    kept = (letter if letter == "'" or unicodedata.category(letter)[0] in "LMN" else " " for letter in plain)
    return " ".join(
        "".join(letter if may_be_heard(letter, languages=SPEAKABLE) else _unaccented(letter) for letter in kept).split()
    )


def letters(words: str) -> str:
    return as_heard(words).replace(" ", "").replace("'", "")


def spelled_as(words: str, heard: Iterable[Part]) -> Words:
    in_doubt = [part.in_doubt for part in heard for _ in letters(part.says)]
    doubted, place = list[bool](), 0
    for letter in words:
        spells = len(letters(letter))
        is_inside_a_word = spells > 0 or (place > 0 and in_doubt[place - 1] and not letter.isspace())
        doubted.append(is_inside_a_word and place < len(in_doubt) and in_doubt[place])
        place += spells
    return marked(words, doubted)


def _unaccented(letter: str) -> str:
    return unicodedata.normalize("NFD", letter)[0]
