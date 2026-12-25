from collections.abc import Callable, Mapping
from dataclasses import dataclass

type Figure = float | None
type Scores = Mapping[tuple[str, str | None], Figure]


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
