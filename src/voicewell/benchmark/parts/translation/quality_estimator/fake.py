from collections.abc import Iterator, Sequence
from itertools import batched

from voicewell.benchmark.machine import Stopped

_BATCH = 3


class FakeQualityEstimator:
    def __init__(self) -> None:
        self.model = "the fake's counting of words"
        self.stops_at_batch: int | None = None
        self.estimated: list[tuple[str, str]] = []

    def estimates(self, shown: Sequence[tuple[str, str]]) -> Iterator[list[float]]:
        for number, batch in enumerate(batched(shown, _BATCH)):
            if number == self.stops_at_batch:
                raise Stopped("The fake Quality estimator can't go on.")
            self.estimated.extend(batch)
            yield [len(said.split()) + len(translation.split()) / 100 for said, translation in batch]
