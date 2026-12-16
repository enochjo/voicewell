"""The Quality estimator's port: how the Translation benchmark has the Korean it showed given its Quality estimate. Its
fake and its adapter sit beside it."""

from collections.abc import Sequence
from typing import Protocol


class QualityEstimator(Protocol):
    """Gives Korean shown its Quality estimate, how far its meaning strays from the English it came from, loading
    whatever it needs only when first asked, so a reading asks it only once playing ends."""

    @property
    def model(self) -> str:
        """Which model estimates, exactly: two estimators naming the same model give the same estimate to the same
        pair."""
        ...

    def estimates(self, shown: Sequence[tuple[str, str]]) -> list[float]:
        """Each of `shown`'s Quality estimate, an error by meaning, in order, each an English Clause and the Korean shown for it, from
        0 to 25, lower being better. Raises Stopped, in one line, when it can't be loaded."""
        ...
