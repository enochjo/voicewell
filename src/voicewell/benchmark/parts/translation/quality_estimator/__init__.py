from collections.abc import Iterator, Sequence
from typing import Protocol


class QualityEstimator(Protocol):
    @property
    def model(self) -> str: ...

    def estimates(self, shown: Sequence[tuple[str, str]]) -> Iterator[list[float]]: ...
