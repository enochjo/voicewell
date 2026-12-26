import json
from collections.abc import Sequence
from pathlib import Path

from voicewell.benchmark.machine.remembered import Queries, Remembered
from voicewell.benchmark.parts.translation.quality_estimator import QualityEstimator

_ESTIMATES = Queries(
    make_table="CREATE TABLE IF NOT EXISTS quality_estimates (pair PRIMARY KEY, estimate NOT NULL)",
    recall="SELECT estimate FROM quality_estimates WHERE pair = ?",
    keep="INSERT OR IGNORE INTO quality_estimates (pair, estimate) VALUES (?, ?)",
)


class Replay:
    def __init__(self, estimator: QualityEstimator, file: Path) -> None:
        self._estimator = estimator
        self._kept = Remembered(file, _ESTIMATES, kind=float)

    def estimates(self, shown: Sequence[tuple[str, str]]) -> list[float]:
        keys = {pair: json.dumps([self._estimator.model, *pair], ensure_ascii=False) for pair in shown}
        kept = {pair: estimate for pair, key in keys.items() if (estimate := self._kept.recall(key)) is not None}
        new = [pair for pair in keys if pair not in kept]
        if new:
            for pair, estimate in zip(new, self._estimator.estimates(new), strict=True):
                self._kept.keep(keys[pair], estimate)
                kept[pair] = estimate
        return [kept[pair] for pair in shown]
