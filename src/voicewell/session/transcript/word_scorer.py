"""The word scorer's spots and candidates: one person's row of heard words lined up into spots, each with the
candidates for what was said there and the inputs the word scorer weighs them by. Fitting, replays and the live app all
build them the same way, so the scorer is taught exactly what it is asked."""

import bisect
import enum
import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, fields

__all__ = [
    "INPUTS",
    "Candidate",
    "HeardWord",
    "Kind",
    "Spot",
    "WordScorerNumbers",
    "spots_of",
    "surest",
]


@dataclass(frozen=True)
class HeardWord:
    """One word one Grid run heard on one Phone: the Phone's name, the Grid run's beat number, its spelling, when it was said
    from `start` to `end` on the session's clock, and the speech model's sureness in it, a chance."""

    phone: str
    grid_run: int
    spelling: str
    start: float
    end: float
    sureness: float

    @property
    def middle(self) -> float:
        return (self.start + self.end) / 2


class Kind(enum.Enum):
    """What a candidate says was said at a spot: a word, or nothing said here."""

    WORD = "word"
    NOTHING = "nothing"


# Every input the word scorer weighs a candidate by, in order, with the kind of candidate it is weighed for, each kept
# as it lowered the Cross-validated Word error rate (#1041); WordScorerNumbers holds a number of each name.
INPUTS: dict[str, Kind] = {
    "nothing_start": Kind.NOTHING,
    # The speech model's sureness in it, a chance, on the Phone surest of it.
    "word_sureness": Kind.WORD,
}


@dataclass(frozen=True)
class Candidate:
    """One answer to "what was said at this spot?": its kind, its spelling for a word ("" otherwise), and the inputs
    the word scorer weighs it by, one for each of INPUTS, in their order."""

    kind: Kind
    spelling: str
    inputs: tuple[float, ...]

    @classmethod
    def of(cls, kind: Kind, spelling: str, **inputs: float) -> "Candidate":
        """The candidate of `kind` and `spelling` with `inputs`, its own kind's inputs by name: its kind's starting
        point, if it has one, 1, and every other input 0."""
        assert all(INPUTS[name] is kind for name in inputs), "a candidate is weighed only by its own kind's inputs"
        start = f"{kind.value}_start"
        return cls(kind, spelling, tuple(1.0 if name == start else inputs.get(name, 0.0) for name in INPUTS))

    def input(self, name: str) -> float:
        """Its input named `name`, one of INPUTS."""
        return self.inputs[list(INPUTS).index(name)]


@dataclass(frozen=True)
class Spot:
    """A place in one person's row where a word may have been said, from `start` to `end` on the session's clock,
    every candidate for what was said there: each spelling heard there once, most heard first, and nothing said here;
    and the words heard there."""

    start: float
    end: float
    middle: float
    candidates: tuple[Candidate, ...]
    heard: tuple[HeardWord, ...]


@dataclass(frozen=True)
class WordScorerNumbers:
    """The word scorer's learned numbers: one weight for each of INPUTS, by the same name. A spot's candidates share its
    chance by their weights, and the likeliest is shown."""

    nothing_start: float
    word_sureness: float

    def chances(self, spot: Spot) -> tuple[float, ...]:
        """The chance each of `spot`'s candidates, in their order, is what was said there; they add up to 1."""
        weights = [self._weight(candidate) for candidate in spot.candidates]
        most = max(weights)
        shares = [math.exp(weight - most) for weight in weights]
        return tuple(share / sum(shares) for share in shares)

    def shown(self, spot: Spot) -> Candidate:
        """The candidate shown at `spot`: the likeliest."""
        return max(spot.candidates, key=self._weight)

    def _weight(self, candidate: Candidate) -> float:
        weights: dict[str, float] = vars(self)
        return sum(weights[name] * x for name, x in zip(INPUTS, candidate.inputs, strict=True))


assert [field.name for field in fields(WordScorerNumbers)] == list(INPUTS), "one learned number for each input"


def surest(heard: Iterable[HeardWord]) -> HeardWord:
    """Of `heard`, the word the speech model was surest of."""
    return max(heard, key=lambda word: word.sureness)


def spots_of(row: Iterable[HeardWord]) -> list[Spot]:
    """One person's row, the words heard in their audio from every Phone's Grid runs, lined up into spots in the order
    said. Two people talking at once never compete for a spot."""
    return [_spot(spot) for spot in _line_up(row)]


@dataclass
class _Lining:
    """A spot while lining up: its words, one from each Grid run at most."""

    words: list[HeardWord]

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
    """`words` lined up into spots in the order said, each Grid run's words joined in turn."""
    runs: dict[tuple[int, str], list[HeardWord]] = {}
    for word in words:
        runs.setdefault((word.grid_run, word.phone), []).append(word)
    spots: list[_Lining] = []
    for run in sorted(runs):
        _join(spots, sorted(runs[run], key=lambda w: w.middle))
    return spots


def _join(spots: list[_Lining], run: list[HeardWord]) -> None:
    """Joins one Grid run's words, in the order said, to `spots`: each to a spot it overlaps or to a new one, matching
    as many as closely as order allows."""
    over = [i for i, spot in enumerate(spots) if spot.end > run[0].start and spot.start < run[-1].end]
    low = over[0] if over else bisect.bisect_left([spot.middle for spot in spots], run[0].middle)
    high = over[-1] + 1 if over else low
    near = spots[low:high]

    def closeness(word: HeardWord, spot: _Lining) -> float | None:
        shared = min(word.end, spot.end) - max(word.start, spot.start)
        return 1 + shared / (max(word.end, spot.end) - min(word.start, spot.start)) if shared > 0 else None

    # best[i][j]: the most closeness from lining up the run's first i words with the first j spots near it.
    best = [[0.0] * (len(near) + 1) for _ in range(len(run) + 1)]
    step = [[""] * (len(near) + 1) for _ in range(len(run) + 1)]
    for i in range(len(run) + 1):
        for j in range(len(near) + 1):
            if i == j == 0:
                continue
            options = []
            if i and j and (gain := closeness(run[i - 1], near[j - 1])) is not None:
                options.append((best[i - 1][j - 1] + gain, 2, "join"))
            # Of a new spot and a spot left alone, the one said later comes last.
            if i:
                later = 1 if not j or run[i - 1].middle >= near[j - 1].middle else 0
                options.append((best[i - 1][j], later, "new"))
            if j:
                later = 1 if not i or near[j - 1].middle > run[i - 1].middle else 0
                options.append((best[i][j - 1], later, "alone"))
            best[i][j], _, step[i][j] = max(options)
    joined: list[_Lining] = []
    i, j = len(run), len(near)
    while i or j:
        match step[i][j]:
            case "join":
                near[j - 1].words.append(run[i - 1])
                joined.append(near[j - 1])
                i, j = i - 1, j - 1
            case "new":
                joined.append(_Lining([run[i - 1]]))
                i -= 1
            case _:
                joined.append(near[j - 1])
                j -= 1
    spots[low:high] = reversed(joined)


def _spot(lining: _Lining) -> Spot:
    words = lining.words
    sureness: dict[str, float] = {}
    for word in words:
        sureness[word.spelling] = max(sureness.get(word.spelling, 0.0), word.sureness)
    # Most heard first, so of words weighed alike, the one more Grid runs heard is shown.
    heard = Counter(word.spelling for word in words)
    spellings = sorted(sureness, key=lambda spelling: (-heard[spelling], spelling))
    candidates = [Candidate.of(Kind.WORD, spelling, word_sureness=sureness[spelling]) for spelling in spellings]
    candidates.append(Candidate.of(Kind.NOTHING, ""))
    return Spot(lining.start, lining.end, lining.middle, tuple(candidates), tuple(words))
