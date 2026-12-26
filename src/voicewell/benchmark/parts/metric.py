from collections.abc import Callable, Mapping
from dataclasses import dataclass

from voicewell.benchmark.said import number_said

type Figure = float | None
type Scores = Mapping[tuple[str, str | None], Figure]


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
class Metric:
    name: str
    meaning: str
    said: Callable[[Figure], str]
    of_a_clip: str = "share"

    def shown(self, clip: Scores) -> ScoredMetric | None:
        figures = tuple(
            ShownFigure(figure or self.of_a_clip, self.said(clip[self.name, figure])) for figure in self._figures(clip)
        )
        return ScoredMetric(self.name, self.meaning, figures) if figures else None

    def condition_said(self, then: Scores | None, *, condition: Scores) -> str | None:
        figures = [
            f"{figure} {self._beside(then, now=condition, figure=figure)}" for figure in self._figures(condition)
        ]
        return f"{self.name}: {', '.join(figures)}" if figures else None

    def clip_said(self, then: Scores | None, *, clip: Scores) -> str | None:
        match self._figures(clip):
            case []:
                return None
            case [None]:
                return f"{self.name} {self._beside(then, now=clip, figure=None)}"
            case _:
                median, worst = (self._beside(then, now=clip, figure=figure) for figure in ("median", "worst"))
                return f"{self.name} {median}, worst {worst}"

    def _figures(self, scores: Scores) -> list[str | None]:
        return [figure for metric, figure in scores if metric == self.name]

    def _beside(self, then: Scores | None, *, now: Scores, figure: str | None) -> str:
        return beside(then, now=now, said=lambda scores: self.said(scores.get((self.name, figure))))


def beside(then: Scores | None, *, now: Scores, said: Callable[[Scores], str]) -> str:
    last, this = None if then is None else said(then), said(now)
    return this if last is None or last == this else f"{last} → {this}"


def percent_said(share: float | None) -> str:
    return "none" if share is None else f"{round(100 * share, 1):g}%"


def seconds_said(value: float | None) -> str:
    return "none" if value is None else f"{number_said(value)} s"
