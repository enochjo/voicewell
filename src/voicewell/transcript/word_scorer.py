"""The word scorer's spots and candidates (spec #709): one person's row of heard words lined up into spots, each with
the candidates for what was said there and the inputs the word scorer weighs them by. Fitting, replays and the live
app build them with this same code, so the scorer is taught exactly what it is asked; its learned numbers are handed
in."""

import bisect
import enum
import math
from collections import defaultdict
from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass, field

__all__ = [
    "INPUTS",
    "Candidate",
    "HeardWord",
    "Kind",
    "Row",
    "RowTurn",
    "Spot",
    "WordScorerNumbers",
    "rows_of",
    "spots_of",
]

# A word heard in no turn on its Phone is in the row of the turn nearest it there, if that lies within this many
# seconds (training examples, ticket #699).
NEAREST_TURN_SECONDS = 0.5
# A word joins a spot whose middle lies within this many seconds of its own: the Phones agree on a word's middle
# within 0.055 s for 99% of words (training examples, ticket #699).
SPOT_SECONDS = 0.1
# The same spelling in another person's row counts against a word when that row's spot lies within this many seconds
# (prototype #702).
OTHER_ROW_SECONDS = 0.25
# The Diarizer's two-at-once chance is read from the row's turns covering a spot's middle, widened this many seconds
# each side (prototype #702).
COVERING_SECONDS = 0.05
# The speech model's sureness is weighed as log-odds, held this far from 0 and 1, and a spot with no top guess spelt
# out weighs as if its surest top guess were this sure in log-odds (prototype #702).
SURENESS_FLOOR = 1e-4
NO_TOP_GUESS_LOG_ODDS = -4.0
# A word heard by more of the row's Phones than the row has counts as at most twice its Phones (prototype #702).
MOST_COVERAGE = 2.0


class Kind(enum.Enum):
    """What a candidate says was said at a spot: a word, nothing said here, or "…", a word was said but none of the
    heard words is it (a Drowned word)."""

    WORD = "word"
    NOTHING = "nothing"
    DROWNED = "drowned"


# Every input the word scorer weighs a candidate by, by name, in order, each with the kind of candidate it is weighed
# for: first a starting point for each kind, 1 for its own kind and 0 for the others, then each kind's own inputs, 0 for
# the other kinds (spec #709, prototype #702). WordScorerNumbers holds one number for each, of the same name.
INPUTS: dict[str, Kind] = {
    "word_start": Kind.WORD,
    "nothing_start": Kind.NOTHING,
    "drowned_start": Kind.DROWNED,
    # The share of the Grid runs with a top-text word here whose top text it is.
    "word_top_guess_share": Kind.WORD,
    # The speech model's sureness in it, as log-odds, on the Phone surest of it.
    "word_sureness": Kind.WORD,
    # The share of the row's Phones that heard any top-text word here.
    "word_phones_hearing_share": Kind.WORD,
    # Its top-guess share here less its largest in another row near the same moment.
    "word_lead_over_other_rows": Kind.WORD,
    # How many Grid runs have a top-text word here.
    "nothing_grid_runs_hearing": Kind.NOTHING,
    # The sureness, as log-odds, of the surest top-text word here.
    "drowned_surest_top_guess": Kind.DROWNED,
    # The Diarizer's chance two people talk at once over the row's turns here.
    "drowned_two_at_once": Kind.DROWNED,
}


@dataclass(frozen=True)
class HeardWord:
    """One word one Grid run heard on one Phone: the Phone's name, the Grid run's beat number, its spelling, when it
    was said from `start` to `end` on the session's clock, whether it is in the Grid run's top text or only a decoder
    runner-up's, and the speech model's sureness in it, a chance."""

    phone: str
    grid_run: int
    spelling: str
    start: float
    end: float
    top: bool
    sureness: float

    @property
    def middle(self) -> float:
        return (self.start + self.end) / 2


@dataclass(frozen=True)
class RowTurn:
    """A stretch of a Phone's audio that is the row's person's, from `start` to `end` on the session's clock, with the
    Diarizer's chance that two people talk at once over it, and how far it rises above its Phone's Background noise
    level, in decibels."""

    phone: str
    start: float
    end: float
    two_at_once: float
    rise: float


@dataclass(frozen=True)
class Row:
    """One person's row: the words heard in their audio, from every Phone's Grid runs, and the turns that are theirs."""

    words: tuple[HeardWord, ...]
    turns: tuple[RowTurn, ...]


@dataclass(frozen=True)
class Candidate:
    """One answer to "what was said at this spot?": its kind, its spelling for a word ("" otherwise), and the inputs
    the word scorer weighs it by, one for each of INPUTS, in their order."""

    kind: Kind
    spelling: str
    inputs: tuple[float, ...]

    @classmethod
    def of(cls, kind: Kind, spelling: str, **inputs: float) -> "Candidate":
        """The candidate of `kind` and `spelling` with `inputs`, its own kind's inputs by name: its kind's starting point
        1, and every other input 0."""
        assert all(INPUTS[name] is kind for name in inputs), "a candidate is weighed only by its own kind's inputs"
        start = f"{kind.value}_start"
        return cls(kind, spelling, tuple(1.0 if name == start else inputs.get(name, 0.0) for name in INPUTS))

    def input(self, name: str) -> float:
        """Its input named `name`, one of INPUTS."""
        return self.inputs[list(INPUTS).index(name)]


@dataclass(frozen=True)
class Spot:
    """A place in one person's row where a word may have been said, from `start` to `end` on the session's clock,
    every candidate for what was said there: each spelling heard there once, nothing said here, and "…"; and the words
    heard there, those of top texts first."""

    start: float
    end: float
    middle: float
    candidates: tuple[Candidate, ...]
    heard: tuple[HeardWord, ...]


@dataclass(frozen=True)
class WordScorerNumbers:
    """The word scorer's learned numbers (spec #709, #702): one weight for each of INPUTS, by the same name, made by
    scripts/fit-scorers; and how much is added to "…"'s score when picking what to show, so an honest gap beats a
    confident wrong word, its chance staying honest."""

    word_start: float
    nothing_start: float
    drowned_start: float
    word_top_guess_share: float
    word_sureness: float
    word_phones_hearing_share: float
    word_lead_over_other_rows: float
    nothing_grid_runs_hearing: float
    drowned_surest_top_guess: float
    drowned_two_at_once: float
    drowned_nudge: float

    @classmethod
    def trusting_the_speech_model(cls, sureness: float) -> "WordScorerNumbers":
        """Numbers that show a word wherever the speech model is at least `sureness` sure of it, a chance, and "…"
        wherever it is not, never "nothing said here", whatever was learned: to try the scorer with, as a played table
        may."""
        weights = dict.fromkeys(INPUTS, 0.0)
        steep = 10.0
        weights |= {"word_sureness": steep, "word_start": -steep * math.log(sureness / (1 - sureness))}
        return cls(**weights | {"nothing_start": -100.0}, drowned_nudge=0.0)

    def chance(self, candidate: Candidate) -> float:
        """The chance `candidate` is what was said at its spot, fitted for each candidate on its own, so a spot's
        chances needn't add up to 1."""
        return 1 / (1 + math.exp(-self._log_odds(candidate)))

    def shown(self, spot: Spot) -> Candidate:
        """The candidate shown at `spot`: the likeliest, with "…" nudged up."""
        return max(
            spot.candidates,
            key=lambda c: self._log_odds(c) + (self.drowned_nudge if c.kind is Kind.DROWNED else 0.0),
        )

    def weighed(self, spot: Spot) -> tuple[tuple[tuple[str, float], ...], float]:
        """Each word heard at `spot` with the chance it is what was said there, likeliest first; and the chance nothing
        was said there."""
        words = sorted(
            ((c.spelling, self.chance(c)) for c in spot.candidates if c.kind is Kind.WORD), key=lambda word: -word[1]
        )
        nothing = next(c for c in spot.candidates if c.kind is Kind.NOTHING)
        return tuple(words), self.chance(nothing)

    def _log_odds(self, candidate: Candidate) -> float:
        weights: dict[str, float] = vars(self)
        return sum(weights[name] * x for name, x in zip(INPUTS, candidate.inputs, strict=True))


def rows_of[Who: Hashable](words: Iterable[HeardWord], turns: Iterable[tuple[Who, RowTurn]]) -> dict[Who, Row]:
    """Each person's row, by who they are, from `words` and `turns`, each turn with whose it is. A word is in the row of
    the turn on its Phone it falls in, of those covering at least half of it, or else the one covering most; of two or
    more, two people heard at once there, the one of whoever that Phone
    hears best of the Phones hearing them then, as a Phone's speech model writes the voice it hears loudest: the turn
    that rises furthest above the loudest of its person's turns over it on any other Phone, any turn of theirs heard
    on no other Phone first; of those, the turn rising furthest above its Phone's Background noise level, then the one
    started last; or, overlapping none, of the turn nearest it there, if that lies within NEAREST_TURN_SECONDS, or
    is the last heard there and the word was said after it, as the Diarizer hears a second or so behind the speech
    model. A row's turns are every turn of its person's, on any Phone, partly within the stretch its words were said
    over."""
    on_phone: dict[str, list[tuple[Who, RowTurn]]] = defaultdict(list)
    of: dict[Who, list[RowTurn]] = defaultdict(list)
    for who, turn in turns:
        on_phone[turn.phone].append((who, turn))
        of[who].append(turn)
    theirs: dict[Who, list[HeardWord]] = defaultdict(list)
    for word in words:
        mine = on_phone.get(word.phone, [])
        covering = {
            at: min(turn.end, word.end) - max(turn.start, word.start)
            for at, (_, turn) in enumerate(mine)
            if turn.start < word.end and word.start < turn.end
        }
        # A turn barely touching the word is the Diarizer's edge, a little off the words.
        most = max(covering.values(), default=0.0)
        overlapping = [mine[at] for at, cover in covering.items() if cover >= min(most, (word.end - word.start) / 2)]
        if len(overlapping) == 1:
            theirs[overlapping[0][0]].append(word)
        elif overlapping:

            def heard_best(one: tuple[Who, RowTurn]) -> tuple[float, float, float]:
                who, turn = one
                elsewhere = max(
                    (
                        other.rise
                        for other in of[who]
                        if other.phone != turn.phone and other.start < turn.end and turn.start < other.end
                    ),
                    default=-math.inf,
                )
                return turn.rise - elsewhere, turn.rise, turn.start

            theirs[max(overlapping, key=heard_best)[0]].append(word)
        elif mine:
            heard_until = max(turn.end for _, turn in mine)
            apart, who, end = min(
                ((max(turn.start - word.end, word.start - turn.end), who, turn.end) for who, turn in mine),
                key=lambda nearest: nearest[0],
            )
            if apart <= NEAREST_TURN_SECONDS or (end == heard_until and word.start >= end):
                theirs[who].append(word)
    rows: dict[Who, Row] = {}
    for who, said in theirs.items():
        start, end = min(word.start for word in said), max(word.end for word in said)
        rows[who] = Row(tuple(said), tuple(turn for turn in of[who] if turn.start < end and start < turn.end))
    return rows


def spots_of(rows: Sequence[Row]) -> list[list[Spot]]:
    """Each row's spots in the order said, for rows heard over the same time. Each row is lined up on its own, so two
    people talking at once never compete for a spot; the other rows only count against a word heard in them too. Each
    Grid run's top-text words keep their order across spots and never share one, and a runner-up word joins the
    nearest spot, or none if no spot is near it."""
    lined_up = [_line_up(row.words) for row in rows]
    shares = [_SharesBySpelling(spots) for spots in lined_up]
    return [
        [_spot(spot, row, [s for o, s in enumerate(shares) if o != r]) for spot in lined_up[r]]
        for r, row in enumerate(rows)
    ]


@dataclass
class _Lining:
    """A spot while lining up: the top-text words in it, one from each Grid run at most, and the runner-ups."""

    tops: list[HeardWord]
    runner_ups: list[HeardWord] = field(default_factory=list)

    @property
    def middle(self) -> float:
        return sum(w.middle for w in self.tops) / len(self.tops)

    def top_shares(self) -> dict[str, float]:
        """Each spelling a top text has here, with its share of the Grid runs whose top text has a word here."""
        shares: dict[str, float] = {}
        for word in self.tops:
            shares[word.spelling] = shares.get(word.spelling, 0.0) + 1 / len(self.tops)
        return shares


def _line_up(words: Iterable[HeardWord]) -> list[_Lining]:
    """`words` lined up into spots in the order said, each Grid run's top text joined in turn."""
    runs: dict[tuple[int, str], list[HeardWord]] = {}
    runner_ups = []
    for word in words:
        if word.top:
            runs.setdefault((word.grid_run, word.phone), []).append(word)
        else:
            runner_ups.append(word)
    spots: list[_Lining] = []
    for run in sorted(runs):
        _join(spots, sorted(runs[run], key=lambda w: w.middle))
    middles = [spot.middle for spot in spots]
    for word in runner_ups:
        place = bisect.bisect_left(middles, word.middle)
        near = [i for i in (place - 1, place) if 0 <= i < len(spots) and abs(middles[i] - word.middle) <= SPOT_SECONDS]
        if near:
            spots[min(near, key=lambda i: (abs(middles[i] - word.middle), i))].runner_ups.append(word)
    return spots


def _join(spots: list[_Lining], run: list[HeardWord]) -> None:
    """Joins one Grid run's top-text words, in the order said, to `spots`: each to a spot near it or to a new one,
    matching as many as closely as order allows (an alignment, as ROVER lines up speech recognisers' outputs)."""
    middles = [spot.middle for spot in spots]
    low = bisect.bisect_left(middles, run[0].middle - 2 * SPOT_SECONDS)
    high = bisect.bisect_right(middles, run[-1].middle + 2 * SPOT_SECONDS)
    near = spots[low:high]

    def closeness(word: HeardWord, spot: _Lining) -> float | None:
        apart = abs(word.middle - spot.middle)
        return 2 - apart / SPOT_SECONDS if apart <= SPOT_SECONDS else None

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
                near[j - 1].tops.append(run[i - 1])
                joined.append(near[j - 1])
                i, j = i - 1, j - 1
            case "new":
                joined.append(_Lining([run[i - 1]]))
                i -= 1
            case _:
                joined.append(near[j - 1])
                j -= 1
    spots[low:high] = reversed(joined)


class _SharesBySpelling:
    """One row's top-text shares by spelling, to look up near a moment."""

    def __init__(self, spots: Sequence[_Lining]) -> None:
        self._heard: dict[str, tuple[list[float], list[float]]] = {}
        for spot in spots:
            for spelling, share in spot.top_shares().items():
                middles, shares = self._heard.setdefault(spelling, ([], []))
                middles.append(spot.middle)
                shares.append(share)
        for middles, shares in self._heard.values():
            order = sorted(range(len(middles)), key=lambda i: middles[i])
            middles[:] = [middles[i] for i in order]
            shares[:] = [shares[i] for i in order]

    def most_near(self, spelling: str, middle: float) -> float:
        """The largest share `spelling` has in a spot within OTHER_ROW_SECONDS of `middle`, 0 if none."""
        middles, shares = self._heard.get(spelling, ([], []))
        low = bisect.bisect_left(middles, middle - OTHER_ROW_SECONDS)
        high = bisect.bisect_right(middles, middle + OTHER_ROW_SECONDS)
        return max(shares[low:high], default=0.0)


def _log_odds(chance: float) -> float:
    chance = min(max(chance, SURENESS_FLOOR), 1 - SURENESS_FLOOR)
    return math.log(chance / (1 - chance))


def _spot(lining: _Lining, row: Row, others: Sequence[_SharesBySpelling]) -> Spot:
    words = lining.tops + lining.runner_ups
    start, end, middle = min(w.start for w in words), max(w.end for w in words), lining.middle
    shares = lining.top_shares()
    sureness: dict[str, float] = {}
    for word in words:
        sureness[word.spelling] = max(sureness.get(word.spelling, 0.0), word.sureness)
    phones_in_row = len({turn.phone for turn in row.turns if turn.start < end and start < turn.end})
    coverage = min(len({w.phone for w in lining.tops}) / max(phones_in_row, 1), MOST_COVERAGE)
    candidates = []
    for spelling in sorted(sureness):
        share = shares.get(spelling, 0.0)
        elsewhere = max((other.most_near(spelling, middle) for other in others), default=0.0)
        candidates.append(
            Candidate.of(
                Kind.WORD,
                spelling,
                word_top_guess_share=share,
                word_sureness=_log_odds(sureness[spelling]),
                word_phones_hearing_share=coverage,
                word_lead_over_other_rows=share - elsewhere,
            )
        )
    surest_top = max((_log_odds(sureness[s]) for s in shares), default=NO_TOP_GUESS_LOG_ODDS)
    two_at_once = max(
        (
            turn.two_at_once
            for turn in row.turns
            if turn.start <= middle + COVERING_SECONDS and turn.end >= middle - COVERING_SECONDS
        ),
        default=0.0,
    )
    candidates.append(Candidate.of(Kind.NOTHING, "", nothing_grid_runs_hearing=len(lining.tops)))
    candidates.append(
        Candidate.of(Kind.DROWNED, "", drowned_surest_top_guess=surest_top, drowned_two_at_once=two_at_once)
    )
    return Spot(start, end, middle, tuple(candidates), tuple(words))
