"""What each benchmark answers for itself, so a run, its comparison and the Viewer never ask which one they hold: its
`Metrics`, as its kept results are read, and its `Benchmark`, as a run plays it."""

import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from voicewell.benchmark.mac import Mac
from voicewell.benchmark.parts.metric import Metric
from voicewell.benchmark.scoring import ClipScore
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.benchmark.stored_outputs.transcripts import Transcripts
from voicewell.benchmark.test_set import Clip
from voicewell.played_table import Played
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import Config
from voicewell.shared.languages import LANGUAGES

# The two benchmarks by name, as scripts/bench is asked for them and a run's results keep them.
type BenchmarkPart = Literal["diarization", "translation"]
# The arrow between a direction's two codes, as written "→", and as typed "→" or "->".
_ARROW = "→"
_TYPED_ARROW = re.compile(r"\s*(?:→|->)\s*")


@dataclass(frozen=True)
class TranslationDirection:
    """Translating from the Source language `source` into the Target language `target`, each by its code; written as
    "eng_Latn→kor_Hang"."""

    source: str
    target: str

    @staticmethod
    def written_as(text: str) -> "TranslationDirection | None":
        """The direction `text` names as two codes either side of "→" or "->", spaces around it allowed; None for any
        other text."""
        codes = _TYPED_ARROW.split(text.strip())
        return TranslationDirection(codes[0], codes[1]) if len(codes) == 2 else None

    def __str__(self) -> str:
        return f"{self.source}{_ARROW}{self.target}"

    def said(self) -> str:
        """As the owner reads it: "English → Korean"."""
        return f"{LANGUAGES[self.source].english_name} → {LANGUAGES[self.target].english_name}"


@dataclass(frozen=True)
class Identity:
    """Which benchmark a run plays, the Source language its Clips are said in, by its code, and its Translation direction,
    None for a benchmark that translates nothing. A run is compared with the last kept that played the same."""

    part: BenchmarkPart
    source: str
    direction: TranslationDirection | None

    @property
    def name(self) -> str:
        """Its name after a run folder's start time, such as "translation-eng_Latn-kor_Hang"."""
        return self.part if self.direction is None else f"{self.part}-{self.source}-{self.direction.target}"

    def kept(self) -> dict[str, str]:
        """As a run's results keep it."""
        direction = {} if self.direction is None else {"direction": str(self.direction)}
        return {"part": self.part, **direction, "languages": self.source}

    def kept_by(self, results: Mapping[str, Any]) -> bool:
        """Whether the run that kept `results` played it."""
        kept = self.kept()
        return (results["part"], results.get("direction")) == (kept["part"], kept.get("direction"))


@dataclass(frozen=True)
class Metrics:
    """A benchmark as the results of a run of it, `identity`, are read: its Metrics, in order; and how the run whose results
    it is given played, line by line."""

    identity: Identity
    every: tuple[Metric, ...]
    run_said: Callable[[dict[str, Any]], list[str]]


@dataclass(frozen=True)
class ReadClause:
    """A Clause the reader was shown in its Target language: the Final words it translates; its translation as it
    first showed and as it showed last; when its words were said, from the first's start to the last's end, on the
    first Phone's Recording; when its translation first reached the reader, on the session's clock; its Latency, in
    seconds; and the Quality estimate of each form, first and final, None where not estimated."""

    said: str
    first: str
    final: str
    from_s: float
    to_s: float
    shown_at: float
    latency_s: float
    first_estimate: float | None
    final_estimate: float | None


class Figures(Protocol):
    """One Clip's figures as one Condition played it."""

    @property
    def clauses(self) -> tuple[ReadClause, ...]:
        """Each Clause its reader was shown; none for a benchmark that translates nothing."""
        ...

    def written(self) -> dict[str, Any]:
        """As a run's results keep it, each Metric by its name."""
        ...


@dataclass(frozen=True)
class ToPlay:
    """What a run plays and by what: the Mac; each Clip of its Test set, whole; the Stored model outputs it is played from, and
    what its Transcript told, once kept; and the Config that plays it."""

    mac: Mac
    clips: tuple[Clip, ...]
    stored_outputs: StoredModelOutputsOnShelf
    transcripts: Transcripts
    config: Config


# Plays one Clip, heard by some of its Phones, any Translation request asked of the translator it is handed.
type PlayClip = Callable[[Clip, Translator], Awaitable[Played]]


@dataclass(frozen=True)
class Playing[F: Figures]:
    """How one run plays: each Clip by `play`, in a process of its own; its Translation requests answered by `translator`, in the
    Benchmark's; and the work once all have played, giving their figures after it and what else the results keep."""

    play: PlayClip
    translator: Translator
    finished: Callable[[list[F]], tuple[list[F], dict[str, Any]]]


class Benchmark[F: Figures](Protocol):
    """A benchmark as a run plays it."""

    @property
    def metrics(self) -> Metrics:
        """How its results are read, saying which run it plays."""
        ...

    def playing(self, run: ToPlay) -> Playing[F]:
        """How `run` plays. Raises Stopped, in one line, when it can't."""
        ...

    def figures(self, clip: Clip, played: Played, scored: ClipScore) -> F:
        """`clip`'s figures as `played`, its words `scored`."""
        ...

    def condition(self, clips: Sequence[F]) -> dict[str, Any]:
        """Each Metric of a Condition as a run's results keep it, of its Clips' figures `clips`."""
        ...
