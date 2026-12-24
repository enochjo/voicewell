"""The Quality estimator's one fake, for the Benchmark's own tests: one fixed rule that is plainly not MetricX, so no test
leans on scores like a real model's."""

from collections.abc import Sequence

from voicewell.benchmark.mac import Stopped


class FakeQualityEstimator:
    """A Quality estimator giving a Clause the number of its Final words, and a hundredth for each word of the translation
    shown: 4.05 for four words shown as five. `estimated` holds each pair estimated, in order. While it `cannot_load`, it
    raises Stopped, as when the model can't be fetched."""

    def __init__(self) -> None:
        self.model = "the fake's counting of words"
        self.cannot_load = False
        self.estimated: list[tuple[str, str]] = []

    def estimates(self, shown: Sequence[tuple[str, str]]) -> list[float]:
        if self.cannot_load:
            raise Stopped("The fake Quality estimator can't be loaded.")
        self.estimated.extend(shown)
        return [len(said.split()) + len(translation.split()) / 100 for said, translation in shown]
