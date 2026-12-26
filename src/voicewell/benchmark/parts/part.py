import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal, Protocol, override

from voicewell.benchmark.machine import Machine
from voicewell.benchmark.parts.metric import Metric, Scores
from voicewell.benchmark.scoring import ClipScore
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.benchmark.stored_outputs.transcripts import Transcripts
from voicewell.benchmark.test_set import Clip
from voicewell.benchmark.test_set.making import SOURCE_LANGUAGE
from voicewell.played_table import Played
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import Config
from voicewell.shared.languages import LANGUAGES

DIARIZATION: Final = "diarization"
TRANSLATION: Final = "translation"
type BenchmarkPart = Literal["diarization", "translation"]
_ARROW = "→"
_TYPED_ARROW = re.compile(r"\s*(?:→|->)\s*")


@dataclass(frozen=True)
class TranslationDirection:
    source: str
    target: str

    @staticmethod
    def written_as(text: str) -> "TranslationDirection":
        source, target = _TYPED_ARROW.split(text.strip())
        return TranslationDirection(source, target)

    @override
    def __str__(self) -> str:
        return f"{self.source}{_ARROW}{self.target}"

    def said(self) -> str:
        return f"{LANGUAGES[self.source].english_name} → {LANGUAGES[self.target].english_name}"


@dataclass(frozen=True)
class Identity:
    direction: TranslationDirection | None

    @property
    def part(self) -> BenchmarkPart:
        return DIARIZATION if self.direction is None else TRANSLATION

    @property
    def source(self) -> str:
        return SOURCE_LANGUAGE if self.direction is None else self.direction.source

    @property
    def name(self) -> str:
        return self.part if self.direction is None else f"{self.part}-{self.source}-{self.direction.target}"


@dataclass(frozen=True)
class Metrics:
    identity: Identity
    every: tuple[Metric, ...]


@dataclass(frozen=True)
class UnestimatedClause:
    said: str
    first: str
    final: str
    from_s: float
    to_s: float
    shown_at: float
    latency_s: float


@dataclass(frozen=True)
class ReadClause(UnestimatedClause):
    first_estimate: float
    final_estimate: float


class Figures(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def scores(self) -> Scores: ...

    @property
    def clauses(self) -> tuple[ReadClause, ...]: ...


@dataclass(frozen=True)
class ToPlay:
    machine: Machine
    clips: tuple[Clip, ...]
    stored_outputs: StoredModelOutputsOnShelf
    transcripts: Transcripts
    config: Config


type PlayClip = Callable[[Clip, Translator], Awaitable[Played]]


@dataclass(frozen=True)
class Finished[F: Figures]:
    figures: tuple[F, ...]
    kept_besides: Mapping[str, object]
    said: tuple[str, ...]


@dataclass(frozen=True)
class Playing[Unfinished, F: Figures]:
    play: PlayClip
    translator: Translator
    finished: Callable[[Sequence[Unfinished]], Finished[F]]


class Benchmark[Unfinished, F: Figures](Protocol):
    @property
    def metrics(self) -> Metrics: ...

    def playing(self, run: ToPlay) -> Playing[Unfinished, F]: ...

    def figures(self, clip: Clip, played: Played, scored: ClipScore) -> Unfinished: ...

    def condition(self, clips: Sequence[F]) -> Scores: ...
