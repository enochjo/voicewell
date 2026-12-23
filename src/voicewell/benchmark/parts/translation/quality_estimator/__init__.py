"""The Quality estimator's port: how the Translation benchmark has each translation it showed given its Quality
estimate. Its fake and its adapter sit beside it."""

from collections.abc import Sequence
from typing import Protocol


class QualityEstimator(Protocol):
    """Gives a translation shown its Quality estimate, how far its meaning strays from the Final words it came from,
    loading whatever it needs only when first asked, so a run asks it only once playing ends."""

    @property
    def model(self) -> str:
        """Which model estimates, exactly: two estimators naming the same model give the same estimate to the same
        pair."""
        ...

    def estimates(self, shown: Sequence[tuple[str, str]]) -> list[float]:
        """The Quality estimate of each of `shown`, in order, each a Clause's Final words and the translation
        shown for it, from 0 to 25, lower being better. Raises Stopped, in one line, when it can't be loaded."""
        ...
