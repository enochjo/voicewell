"""How a Metric's kept figures are said, marked and shown, wherever a run is read: beside the last run in its comparison,
as better or worse in the Viewer's Whole run panel, and in a Clip's scores."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

# A Clip's or a Condition's figures, as a run's results keep them.
type Kept = Mapping[str, Any]
# How a figure moved since the last run, as their comparison judges it.
type Moved = Literal["better", "worse", "about the same"]


@dataclass(frozen=True)
class ShownFigure:
    """One figure of a Metric as the Viewer shows it: its name, such as median; and its value with its unit, or none."""

    name: str
    value: str


@dataclass(frozen=True)
class ScoredMetric:
    """One Metric of a Clip as the Viewer shows it: what it means, said plainly; and its figures."""

    name: str
    meaning: str
    figures: tuple[ShownFigure, ...]


@dataclass(frozen=True)
class WholeRunMark:
    """How one figure of a Condition moved since the last run, as their comparison judges it: the Condition; its name, such
    as "Latency, median"; its value in the last run, None with no last run, and in this one, with its unit, or none;
    and better, worse or about the same."""

    condition: str
    name: str
    last_run: str | None
    this_run: str
    moved: Moved


@dataclass(frozen=True)
class Judged:
    """How a Metric with a target is judged: each figure a Condition keeps of it, by the name the Viewer marks it with, the
    first alone deciding whether the Condition got worse; and how far a value is from the best, given the Condition."""

    figures: Mapping[str, str]
    off_by: Callable[[float, Kept], float]


@dataclass(frozen=True)
class Metric:
    """One Metric: its name, as results keep its figures and the Viewer shows them; what it tells, said plainly; how a
    value is said, with its unit; how it is judged, None for one only reported; and what its one figure of a Clip is
    called, where it keeps no more."""

    name: str
    meaning: str
    said: Callable[[Any], str]
    judged: Judged | None
    of_a_clip: str = "share"

    def shown(self, clip: Kept) -> ScoredMetric | None:
        """Its figures of `clip` as the Viewer shows them, None for none kept."""
        if self.name not in clip:
            return None
        kept = clip[self.name]
        figures = kept if isinstance(kept, Mapping) else {self.of_a_clip: kept}
        return ScoredMetric(
            self.name, self.meaning, tuple(ShownFigure(figure, self.said(value)) for figure, value in figures.items())
        )

    def condition_said(self, then: Kept | None, condition: Kept) -> str | None:
        """Its figures of `condition`, each after the last run's of `then` where they differ, None with no last run:
        "Coverage: median 75% → 80%, minimum 60%"; None for none kept."""
        if self.name not in condition:
            return None
        figures = (f"{figure} {self._beside(then, condition, figure)}" for figure in condition[self.name])
        return f"{self.name}: {', '.join(figures)}"

    def clip_said(self, then: Kept | None, clip: Kept) -> str | None:
        """As `condition_said`, of `clip`, its median said as its one figure is: "Latency 3 s → 4 s, worst 5 s"."""
        if self.name not in clip:
            return None
        if not isinstance(clip[self.name], Mapping):
            return f"{self.name} {self._beside(then, clip, None)}"
        median, worst = (self._beside(then, clip, figure) for figure in ("median", "worst"))
        return f"{self.name} {median}, worst {worst}"

    def marks(self, then: Kept | None, condition: Kept) -> list[WholeRunMark]:
        """How each figure it is judged by moved in `condition` since the last run's `then`, None with no last run;
        about the same where either run has none."""
        if self.judged is None or self.name not in condition:
            return []
        marks = []
        for figure, named in self.judged.figures.items():
            was, now = _figure(then or {}, self.name, figure), condition[self.name][figure]
            moved: Moved = "about the same"
            if was is not None and now is not None and was != now:
                closer = self.judged.off_by(now, condition) < self.judged.off_by(was, condition)
                moved = "better" if closer else "worse"
            last_run = None if then is None else self.said(was)
            marks.append(WholeRunMark(condition["condition"], f"{self.name}, {named}", last_run, self.said(now), moved))
        return marks

    @property
    def headline(self) -> str | None:
        """The name of the mark a Condition is judged by; None for a Metric only reported."""
        return None if self.judged is None else f"{self.name}, {next(iter(self.judged.figures.values()))}"

    def _beside(self, then: Kept | None, now: Kept, figure: str | None) -> str:
        return beside(then, now, lambda kept: self.said(_figure(kept, self.name, figure)))


def _figure(kept: Kept, metric: str, figure: str | None) -> Any:
    """What `kept` holds as `figure` of `metric`, or as its one figure for None; None where it holds none."""
    return kept.get(metric) if figure is None else kept.get(metric, {}).get(figure)


def beside(then: Kept | None, now: Kept, said: Callable[[Kept], str]) -> str:
    """What `said` says of the figures `now`, after what it says of the last run's, `then`, where they differ: "75% →
    80%"; alone with no last run, None."""
    last, this = None if then is None else said(then), said(now)
    return this if last is None or last == this else f"{last} → {this}"


def number_said(value: float | None) -> str:
    """A figure's value as said beside its name, to two places, or none."""
    return "none" if value is None else f"{round(value, 2):g}"


def counted(number: float, thing: str) -> str:
    """`number` of `thing`, as said: "1 Clip", "3 voices"."""
    return f"{number_said(number)} {thing}{'s' * (number != 1)}"


def percent_said(share: float | None) -> str:
    """A share as said, to a tenth of a percent, such as 72.7%, or none."""
    return "none" if share is None else f"{round(100 * share, 1):g}%"


def seconds_said(value: float | None) -> str:
    """Seconds as said, such as 3.12 s, or none."""
    return "none" if value is None else f"{number_said(value)} s"
