"""What each benchmark answers for itself, so a run, its comparison and the Viewer never ask which one they hold: its
`Metrics`, as its kept results are read, and its `Benchmark`, as a run plays it."""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

from voicewell.benchmark.clips import Clip
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.parts.metric import Metric
from voicewell.benchmark.scoring import ClipScore
from voicewell.benchmark.stored_outputs.hand_offs import HandOffs
from voicewell.benchmark.stored_outputs.on_shelf import PlayedBack, StoredModelOutputsOnShelf
from voicewell.benchmark.viewer_file import ViewerClause
from voicewell.played_table import Dials
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import Config
from voicewell.shared import languages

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
        return f"{languages.english_name(self.source)} → {languages.english_name(self.target)}"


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


# Each kind of Error a Clause may be, by its name in the Errors list.
type ClauseErrorKind = Literal["Haiku explained instead of translating", "Left untranslated", "Slow to appear"]
# Whether a Clause, said as `said` and shown to its reader at last as `shown` after `latency_s` seconds, is an Error.
type ClauseRule = Callable[[str, str, float], bool]


@dataclass(frozen=True)
class Metrics:
    """A benchmark as the results of a run of it, `identity`, are read: its Metrics, in order; each kind of Error a Clause
    may be, and its rule, in the order listed; and how the run whose results it is given played, line by line."""

    identity: Identity
    every: tuple[Metric, ...]
    clause_rules: Mapping[ClauseErrorKind, ClauseRule]
    run_said: Callable[[dict[str, Any]], list[str]]


class Figures(Protocol):
    """One Clip's figures as one Condition played it."""

    @property
    def clauses(self) -> tuple[ViewerClause, ...]:
        """Each Clause its reader was shown; none for a benchmark that translates nothing."""
        ...

    def written(self) -> dict[str, Any]:
        """As a run's results keep it, each Metric by its name."""
        ...


@dataclass(frozen=True)
class ToPlay:
    """What a run plays and by what: the Mac; each Clip of its Test set, and each Clip play by its name, in order, a Clip
    heard by some of its Phones; their Stored model outputs; and the checkout and Config that play them."""

    mac: Mac
    clips: tuple[Clip, ...]
    plays: Mapping[str, Clip]
    stored_outputs: StoredModelOutputsOnShelf
    code: Path
    config: Config


@dataclass(frozen=True)
class Playing[F: Figures]:
    """How one run plays: each Clip's dials, by its name; who answers the Translation requests, `answered_after_s` after
    each is asked for on the session clock; the reader Phone and its language; the hand-offs reused, each None for none;
    and the work once all have played, giving their figures after it and what else the results keep."""

    dials: Callable[[str], Dials]
    translator: Translator
    answered_after_s: float
    reader: tuple[str, str] | None
    hand_offs: HandOffs | None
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

    def figures(self, clip: Clip, back: PlayedBack, scored: ClipScore) -> F:
        """`clip`'s figures as `back` played it, its words `scored`."""
        ...

    def condition(self, clips: Sequence[F]) -> dict[str, Any]:
        """Each Metric of a Condition as a run's results keep it, of its Clips' figures `clips`."""
        ...
