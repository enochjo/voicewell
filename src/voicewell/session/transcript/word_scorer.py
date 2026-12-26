import bisect
import math
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "Candidate",
    "HeardWord",
    "Spot",
    "WordScorerNumbers",
    "spots_of",
    "surest",
]


@dataclass(frozen=True)
class HeardWord:
    phone: str
    grid_run: int
    spelling: str
    start: float
    end: float
    sureness: float

    @property
    def middle(self) -> float:
        return (self.start + self.end) / 2


@dataclass(frozen=True)
class Candidate:
    spelling: str | None
    inputs: tuple[float, float]


@dataclass(frozen=True)
class Spot:
    start: float
    end: float
    middle: float
    candidates: tuple[Candidate, ...]
    heard: tuple[HeardWord, ...]


@dataclass(frozen=True)
class WordScorerNumbers:
    nothing_start: float
    word_sureness: float

    def chances(self, spot: Spot) -> tuple[float, ...]:
        weights = [self._weight(candidate) for candidate in spot.candidates]
        most = max(weights)
        shares = [math.exp(weight - most) for weight in weights]
        return tuple(share / sum(shares) for share in shares)

    def shown(self, spot: Spot) -> Candidate:
        return max(spot.candidates, key=self._weight)

    def _weight(self, candidate: Candidate) -> float:
        nothing, sureness = candidate.inputs
        return self.nothing_start * nothing + self.word_sureness * sureness


def surest(heard: Iterable[HeardWord]) -> HeardWord:
    return max(heard, key=lambda word: word.sureness)


def spots_of(row: Iterable[HeardWord]) -> list[Spot]:
    return [_spot(spot) for spot in _line_up(row)]


@dataclass(frozen=True)
class _Lining:
    words: tuple[HeardWord, ...]

    @property
    def middle(self) -> float:
        return sum(w.middle for w in self.words) / len(self.words)

    @property
    def start(self) -> float:
        return min(w.start for w in self.words)

    @property
    def end(self) -> float:
        return max(w.end for w in self.words)


def _line_up(words: Iterable[HeardWord]) -> list[_Lining]:
    runs: dict[tuple[int, str], list[HeardWord]] = {}
    for word in words:
        runs.setdefault((word.grid_run, word.phone), []).append(word)
    spots: list[_Lining] = []
    for number in sorted(runs):
        run = sorted(runs[number], key=lambda w: w.middle)
        where = _where(run, spots)
        spots[where.start : where.stop] = _joined(run, spots[where.start : where.stop])
    return spots


def _where(run: Sequence[HeardWord], spots: Sequence[_Lining]) -> range:
    over = [i for i, spot in enumerate(spots) if spot.end > run[0].start and spot.start < run[-1].end]
    if over:
        return range(over[0], over[-1] + 1)
    between = bisect.bisect_left([spot.middle for spot in spots], run[0].middle)
    return range(between, between)


def _joined(run: Sequence[HeardWord], near: Sequence[_Lining]) -> list[_Lining]:
    step = _likeliest_steps(run, near)
    joined: list[_Lining] = []
    i, j = len(run), len(near)
    while i or j:
        match step[i][j]:
            case "join":
                joined.append(_Lining((*near[j - 1].words, run[i - 1])))
                i, j = i - 1, j - 1
            case "new":
                joined.append(_Lining((run[i - 1],)))
                i -= 1
            case "alone":
                joined.append(near[j - 1])
                j -= 1
    joined.reverse()
    return joined


type _Step = Literal["join", "new", "alone"]


def _likeliest_steps(run: Sequence[HeardWord], near: Sequence[_Lining]) -> list[list[_Step]]:
    best = [[0.0] * (len(near) + 1) for _ in range(len(run) + 1)]
    step: list[list[_Step]] = [["alone"] * (len(near) + 1) for _ in range(len(run) + 1)]
    for i in range(len(run) + 1):
        for j in range(len(near) + 1):
            if i == j == 0:
                continue
            options: list[tuple[float, int, _Step]] = []
            if i and j and (gain := _closeness(run[i - 1], near[j - 1])) is not None:
                options.append((best[i - 1][j - 1] + gain, 2, "join"))
            if i:
                later = 1 if not j or run[i - 1].middle >= near[j - 1].middle else 0
                options.append((best[i - 1][j], later, "new"))
            if j:
                later = 1 if not i or near[j - 1].middle > run[i - 1].middle else 0
                options.append((best[i][j - 1], later, "alone"))
            best[i][j], _, step[i][j] = max(options)
    return step


def _closeness(word: HeardWord, spot: _Lining) -> float | None:
    shared = min(word.end, spot.end) - max(word.start, spot.start)
    return 1 + shared / (max(word.end, spot.end) - min(word.start, spot.start)) if shared > 0 else None


def _spot(lining: _Lining) -> Spot:
    words = lining.words
    sureness: dict[str, float] = {}
    for word in words:
        sureness[word.spelling] = max(sureness.get(word.spelling, 0.0), word.sureness)
    heard = Counter(word.spelling for word in words)
    spellings = sorted(sureness, key=lambda spelling: (-heard[spelling], spelling))
    candidates = [Candidate(spelling, (0.0, sureness[spelling])) for spelling in spellings]
    candidates.append(Candidate(None, (1.0, 0.0)))
    return Spot(lining.start, lining.end, lining.middle, tuple(candidates), words)
