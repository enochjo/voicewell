"""The Meaning scorer's port: how the Translation route has the Korean it showed scored by meaning. Its fake and its
adapter sit beside it."""

from collections.abc import Sequence
from typing import Protocol


class MeaningScorer(Protocol):
    """Scores Korean shown by how far its meaning strays from the English it came from, loading whatever it needs only
    when first asked, so a reading asks it only once playing ends."""

    @property
    def model(self) -> str:
        """Which model scores, exactly: two scorers naming the same model give the same score to the same pair."""
        ...

    def scores(self, shown: Sequence[tuple[str, str]]) -> list[float]:
        """Each of `shown`'s error score by meaning, in order, each an English Clause and the Korean shown for it, from
        0 to 25, lower being better. Raises Stopped, in one line, when it can't be loaded."""
        ...
