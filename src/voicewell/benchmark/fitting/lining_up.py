import bisect
from collections.abc import Sequence
from dataclasses import dataclass

from voicewell.benchmark.scoring.alignment import COLLAR_SECONDS, scored_text
from voicewell.benchmark.test_set import Word
from voicewell.session.transcript.word_scorer import Spot


@dataclass(frozen=True, order=True)
class _Worth:
    right: int
    given: int
    nearness: float


@dataclass(frozen=True, order=True)
class _Reached:
    worth: _Worth
    last_pair: int


@dataclass(frozen=True)
class _Pair:
    said: str
    spot: int
    pair_before: int


_NO_PAIR = -1
_NOTHING_REACHED = _Reached(_Worth(0, 0, 0.0), _NO_PAIR)


class _BestReached:
    def __init__(self, spots: int) -> None:
        self._tree = [_NOTHING_REACHED] * (spots + 1)

    def before(self, spot: int) -> _Reached:
        found = _NOTHING_REACHED
        while spot > 0:
            found = max(found, self._tree[spot])
            spot -= spot & -spot
        return found

    def reach(self, spot: int, reached: _Reached) -> None:
        place = spot + 1
        while place < len(self._tree):
            self._tree[place] = max(self._tree[place], reached)
            place += place & -place


def lined_up(spots: Sequence[Spot], reference: Sequence[Word], *, language: str) -> dict[int, str]:
    middles = [spot.middle for spot in spots]
    spellings = [
        {scored_text(c.spelling, language=language) for c in spot.candidates if c.spelling is not None}
        for spot in spots
    ]
    best = _BestReached(len(spots))
    pairs: list[_Pair] = []
    for word in reference:
        if not (said := scored_text(word.text, language=language)):
            continue
        could_be = [
            (spot, best.before(spot))
            for spot in _near(word, middles)
            if said in spellings[spot] or word.start_s <= middles[spot] <= word.end_s
        ]
        for spot, before in could_be:
            pairs.append(_Pair(said, spot, before.last_pair))
            apart = abs(middles[spot] - (word.start_s + word.end_s) / 2)
            worth = _Worth(
                before.worth.right + (said in spellings[spot]), before.worth.given + 1, before.worth.nearness - apart
            )
            best.reach(spot, _Reached(worth, len(pairs) - 1))
    return _followed_back(pairs, best.before(len(spots)).last_pair)


def _near(word: Word, middles: Sequence[float]) -> range:
    return range(
        bisect.bisect_left(middles, word.start_s - COLLAR_SECONDS),
        bisect.bisect_right(middles, word.end_s + COLLAR_SECONDS),
    )


def _followed_back(pairs: Sequence[_Pair], last: int) -> dict[int, str]:
    said_at = {}
    while last != _NO_PAIR:
        pair = pairs[last]
        said_at[pair.spot] = pair.said
        last = pair.pair_before
    return said_at
