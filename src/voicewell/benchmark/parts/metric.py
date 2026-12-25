from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal

type Figure = float | None
type Scores = Mapping[tuple[str, str | None], Figure]
type Moved = Literal["better", "worse", "about the same"]


@dataclass(frozen=True)
class KeptClip:
    name: str
    scores: Scores


@dataclass(frozen=True)
class KeptCondition:
    name: str
    scores: Scores
    clips: tuple[KeptClip, ...]


@dataclass(frozen=True)
class ShownFigure:
    name: str
    value: str


@dataclass(frozen=True)
class ScoredMetric:
    name: str
    meaning: str
    figures: tuple[ShownFigure, ...]


@dataclass(frozen=True)
class WholeRunMark:
    condition: str
    name: str
    last_run: str | None
    this_run: str
    moved: Moved


@dataclass(frozen=True)
class Judged:
    figures: Mapping[str, str]
    off_by: Callable[[float, Scores], float]


@dataclass(frozen=True)
class Metric:
    name: str
    meaning: str
    said: Callable[[Figure], str]
    judged: Judged | None
    of_a_clip: str = "share"

    def shown(self, clip: Scores) -> ScoredMetric | None:
        figures = tuple(
            ShownFigure(figure or self.of_a_clip, self.said(clip[self.name, figure])) for figure in self._figures(clip)
        )
        return ScoredMetric(self.name, self.meaning, figures) if figures else None

    def condition_said(self, then: Scores | None, condition: Scores) -> str | None:
        figures = [f"{figure} {self._beside(then, condition, figure)}" for figure in self._figures(condition)]
        return f"{self.name}: {', '.join(figures)}" if figures else None

    def clip_said(self, then: Scores | None, clip: Scores) -> str | None:
        match self._figures(clip):
            case []:
                return None
            case [None]:
                return f"{self.name} {self._beside(then, clip, None)}"
            case _:
                median, worst = (self._beside(then, clip, figure) for figure in ("median", "worst"))
                return f"{self.name} {median}, worst {worst}"

    def marks(self, then: Scores | None, condition: KeptCondition) -> list[WholeRunMark]:
        if self.judged is None or not self._figures(condition.scores):
            return []
        marks = []
        for figure, named in self.judged.figures.items():
            was, now = (then or {}).get((self.name, figure)), condition.scores[self.name, figure]
            moved: Moved = "about the same"
            if was is not None and now is not None and was != now:
                closer = self.judged.off_by(now, condition.scores) < self.judged.off_by(was, condition.scores)
                moved = "better" if closer else "worse"
            last_run = None if then is None else self.said(was)
            marks.append(WholeRunMark(condition.name, f"{self.name}, {named}", last_run, self.said(now), moved))
        return marks

    @property
    def headline(self) -> str | None:
        return None if self.judged is None else f"{self.name}, {next(iter(self.judged.figures.values()))}"

    def _figures(self, scores: Scores) -> list[str | None]:
        return [figure for metric, figure in scores if metric == self.name]

    def _beside(self, then: Scores | None, now: Scores, figure: str | None) -> str:
        return beside(then, now, lambda scores: self.said(scores.get((self.name, figure))))


def scores_of(kept: Mapping[str, object]) -> Scores:
    scores: dict[tuple[str, str | None], Figure] = {}
    for metric, held in kept.items():
        for figure, value in held.items() if isinstance(held, dict) else ((None, held),):
            if value is None or isinstance(value, int | float):
                scores[metric, figure] = value
    return scores


def beside(then: Scores | None, now: Scores, said: Callable[[Scores], str]) -> str:
    last, this = None if then is None else said(then), said(now)
    return this if last is None or last == this else f"{last} → {this}"


def number_said(value: float | None) -> str:
    return "none" if value is None else f"{round(value, 2):g}"


def counted(number: float, thing: str) -> str:
    return f"{number_said(number)} {thing}{'s' * (number != 1)}"


def percent_said(share: float | None) -> str:
    return "none" if share is None else f"{round(100 * share, 1):g}%"


def seconds_said(value: float | None) -> str:
    return "none" if value is None else f"{number_said(value)} s"
