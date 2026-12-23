"""The Quality estimator's one fake, for the Benchmark's own tests: one fixed rule that is plainly not MetricX, so no test
leans on scores like a real model's."""

from collections.abc import Sequence

# The highest score, the furthest in meaning, as MetricX's.
_WORST = 25.0


class FakeQualityEstimator:
    """A Quality estimator estimating each translation by the share of its Final words missing from it in capitals,
    as the translator's fake writes them, 0 when none is and 25 when all are."""

    def __init__(self) -> None:
        self.model = "the fake's capitals rule"

    def estimates(self, shown: Sequence[tuple[str, str]]) -> list[float]:
        return [_score(said, translation) for said, translation in shown]


def _score(said: str, translation: str) -> float:
    words = said.split()
    if not words:
        return 0.0
    missing = sum(word.upper() not in translation.split() for word in words)
    return round(_WORST * missing / len(words), 4)
