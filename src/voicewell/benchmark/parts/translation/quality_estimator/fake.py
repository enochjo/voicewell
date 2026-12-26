from collections.abc import Sequence

from voicewell.benchmark.machine import Stopped


class FakeQualityEstimator:
    def __init__(self) -> None:
        self.model = "the fake's counting of words"
        self.cannot_load = False
        self.estimated: list[tuple[str, str]] = []

    def estimates(self, shown: Sequence[tuple[str, str]]) -> list[float]:
        if self.cannot_load:
            raise Stopped("The fake Quality estimator can't be loaded.")
        self.estimated.extend(shown)
        return [len(said.split()) + len(translation.split()) / 100 for said, translation in shown]
