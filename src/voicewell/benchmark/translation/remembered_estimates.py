"""Quality estimates remembered on the Mac, shared by every checkout, so a pair of what was said and the translation
shown for it is estimated once by a given model, ever, and the model is loaded only when some pair is new to it."""

import json
from collections.abc import Sequence
from pathlib import Path

from voicewell.benchmark.remembered import Remembered
from voicewell.benchmark.translation.quality_estimator import QualityEstimator


class RememberedEstimates:
    """`estimator`, its estimates remembered in the file `file` by its model and the exact pair, (said, translated),
    naming no language as the model is told none: each pair new to that model is estimated once, all new pairs at once,
    and the rest are answered from the estimates kept.
    `fresh` and `remembered` count the different pairs each way."""

    def __init__(self, estimator: QualityEstimator, file: Path) -> None:
        self._estimator = estimator
        self._kept = Remembered[float](file, "quality_estimates", "pair", "estimate")
        self.fresh = 0
        self.remembered = 0

    def estimates(self, shown: Sequence[tuple[str, str]]) -> list[float]:
        """Each of `shown`'s Quality estimate, in order, as the estimator gives it. Raises Stopped, in one line, when
        some pair is new and the estimator can't be loaded."""
        keys = {pair: json.dumps([self._estimator.model, *pair], ensure_ascii=False) for pair in shown}
        kept = {pair: estimate for pair, key in keys.items() if (estimate := self._kept.recall(key)) is not None}
        new = [pair for pair in keys if pair not in kept]
        if new:
            for pair, estimate in zip(new, self._estimator.estimates(new), strict=True):
                self._kept.keep(keys[pair], estimate)
                kept[pair] = estimate
        self.fresh += len(new)
        self.remembered += len(keys) - len(new)
        return [kept[pair] for pair in shown]
