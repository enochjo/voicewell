"""What each part of the Benchmark, the Diarization benchmark or the Translation benchmark, answers for itself, so the
shared run, comparison, playing and Viewer never ask which part they hold: a slot every part must fill, so a part that
forgets one fails loudly. Its `Benchmark` is the part as a run plays it; its `Metrics`, the part as its kept results
are read, compared and shown, which a run folder alone gives back."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar, Protocol, Self

from voicewell.benchmark.clips import Clip
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.scoring import ClipScore
from voicewell.benchmark.stored_outputs.on_shelf import PlayedBack
from voicewell.benchmark.viewer.file import (
    BenchmarkPart,
    ErrorKind,
    Moved,
    ScoredMetric,
    ViewerClause,
    WholeRunMark,
)
from voicewell.bubbles.translator import Translator


class Figures(Protocol):
    """One Clip's figures as one Condition played it, of whichever part."""

    @property
    def name(self) -> str: ...

    @property
    def clauses(self) -> tuple[ViewerClause, ...]:
        """Each Clause its reader was shown; none for a part that translates nothing."""
        ...

    def written(self) -> dict[str, Any]:
        """As a run's results keep it."""
        ...

    def shown(self) -> tuple[ScoredMetric, ...]:
        """Its part's Metrics as the Viewer shows them."""
        ...


@dataclass(frozen=True)
class Identity:
    """Which run a part plays: the part's name, as scripts/bench is asked for it; its Translation direction as a run's
    results keep it, None for a part that plays none; and its name after a run folder's start time, such as
    "translation-eng_Latn-kor_Hang". Its last kept run is the last that kept it."""

    part: BenchmarkPart
    direction: str | None
    name: str

    def kept(self) -> dict[str, str]:
        """As a run's results keep it."""
        return {"part": self.part} | ({} if self.direction is None else {"direction": self.direction})

    def kept_by(self, results: Mapping[str, Any]) -> bool:
        """Whether the run that kept `results` played it."""
        return (results["part"], results.get("direction")) == (self.part, self.direction)


@dataclass(frozen=True)
class Playing[F: Figures]:
    """What playing one run of a part takes: who answers the players' guesses and Translation requests, each answer
    arriving `answered_after_s` after it is asked for on the session clock; the reader Phone and the language it reads,
    None for none; and the work once every Clip has played, giving the Clips' figures after it and the counts the run's
    results keep of it."""

    asked: Translator
    answered_after_s: float
    reader: tuple[str, str] | None
    finished: Callable[[list[F]], tuple[list[F], dict[str, Any]]]


@dataclass(frozen=True)
class MarkedFigure:
    """One figure of a Condition the Whole run panel marks: its Metric and figure as a run's results keep them; its name
    after the Metric's, as the panel says it; how its value is said; how far a value is from the best, given the
    Condition, lower being better; and whether a Condition's square and the run's verdict are judged by it."""

    metric: str
    figure: str
    named: str
    said: Callable[[Any], str]
    off_by: Callable[[float, Mapping[str, Any]], float]
    headline: bool

    @property
    def name(self) -> str:
        """As the Whole run panel names it: "Latency, median"."""
        return f"{self.metric}, {self.named}"


# Whether a Clause, said as `said` and shown to its reader at last as `shown` after `latency_s` seconds, is an Error.
type ClauseRule = Callable[[str, str, float], bool]


class Metrics(ABC):
    """A part's Metrics as its kept results are read, compared and shown."""

    # The part's name, as its Identity has it.
    part: ClassVar[BenchmarkPart]

    @classmethod
    @abstractmethod
    def of(cls, results: Mapping[str, Any]) -> Self:
        """The Metrics of the run that kept `results`."""

    @property
    @abstractmethod
    def identity(self) -> Identity:
        """Which run it reads."""

    @property
    @abstractmethod
    def source(self) -> str:
        """The Source language its Clips are said in."""

    @property
    @abstractmethod
    def target(self) -> str | None:
        """The Target language its reader reads, None for none."""

    @property
    @abstractmethod
    def title(self) -> str:
        """The part's name as the Viewer's title ends with it: "in Diarization"."""

    @property
    @abstractmethod
    def marked(self) -> tuple[MarkedFigure, ...]:
        """Each figure of a Condition the Whole run panel marks, in order; one whose Metric a Condition lacks is left
        out."""

    @property
    @abstractmethod
    def clause_rules(self) -> Mapping[ErrorKind, ClauseRule]:
        """Each kind of Error a Clause may be, and its rule, in the order listed; none for a part that translates
        nothing."""

    @abstractmethod
    def said(self, clips: int) -> str:
        """The first line of its comparison as said, playing `clips` Clips."""

    @abstractmethod
    def condition_said(self, then: dict[str, Any] | None, condition: dict[str, Any]) -> list[str]:
        """A Condition's figures, `then` in the last run → in `condition`, as said; None with no last run."""

    @abstractmethod
    def clip_said(self, then: dict[str, Any] | None, clip: dict[str, Any]) -> list[str]:
        """A Clip's figures, `then` in the last run → in `clip`, as said; None with no last run."""

    @abstractmethod
    def run_said(self, now: dict[str, Any]) -> list[str]:
        """How the run of the results `now` played, besides its figures, as said."""

    @property
    def headline(self) -> frozenset[str]:
        """The Whole run marks, by name, a Condition's square and the run's verdict are judged by."""
        return frozenset(figure.name for figure in self.marked if figure.headline)

    def marks(self, condition: dict[str, Any], then: dict[str, Any] | None) -> list[WholeRunMark]:
        """How each figure of `condition` moved since the last run's figures `then`, None with no last run; about the
        same where either run has none."""
        marks = []
        for figure in self.marked:
            if figure.metric not in condition:
                continue
            was = None if then is None else then.get(figure.metric, {}).get(figure.figure)
            now = condition[figure.metric][figure.figure]
            moved: Moved = "about the same"
            if was is not None and now is not None and was != now:
                moved = "better" if figure.off_by(now, condition) < figure.off_by(was, condition) else "worse"
            marks.append(
                WholeRunMark(
                    self.source,
                    self.target,
                    condition["condition"],
                    figure.name,
                    None if then is None else figure.said(was),
                    figure.said(now),
                    moved,
                )
            )
        return marks


class Benchmark[F: Figures](ABC):
    """A part as a run plays it."""

    @property
    @abstractmethod
    def source(self) -> str:
        """The Source language whose Clips it plays."""

    @property
    @abstractmethod
    def cross_validates(self) -> bool:
        """Whether each Clip is played with the Voice decision fitted on the other Clips of its Test set (ADR 181),
        who-spoke-when played every time; else with today's dials, its hand-off taken from the Mac's cache if there."""

    @property
    @abstractmethod
    def metrics(self) -> Metrics:
        """Its Metrics, as its kept results are read, which say which run it plays."""

    @abstractmethod
    def playing(self, mac: Mac) -> Playing[F]:
        """What playing one run on `mac` takes."""

    @abstractmethod
    def figures(self, clip: Clip, back: PlayedBack, scored: ClipScore) -> F:
        """`clip`'s figures as `back` played it, its words `scored`."""

    @abstractmethod
    def condition(self, name: str, clips: Sequence[F]) -> dict[str, Any]:
        """The Condition `name` as a run's results keep it, of its Clips' figures `clips`."""
