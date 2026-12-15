"""Meaning scores remembered on the Mac, shared by every checkout, so a pair of what was said and the translation shown
for it is scored once by a given model, ever, and the model is loaded only when some pair is new to it."""

import json
from collections.abc import Sequence
from pathlib import Path

from voicewell.bench.remembered import Remembered
from voicewell.bench.translation.meaning_scorer import MeaningScorer


class RememberedScores:
    """`scorer`, its scores remembered in the file `file` by its model and the exact pair, (said, translated), naming
    no language as the model is told none, so pairs kept before languages were data are still found: each pair new to
    that model is scored once, all new pairs in one ask, and the rest are answered from the scores kept. `fresh` and
    `remembered` count the different pairs each way."""

    def __init__(self, scorer: MeaningScorer, file: Path) -> None:
        self._scorer = scorer
        self._kept = Remembered[float](file, "meaning_scores", "scored", "score")
        self.fresh = 0
        self.remembered = 0

    def scores(self, shown: Sequence[tuple[str, str]]) -> list[float]:
        """Each of `shown`'s score, in order, as the scorer gives it. Raises Stopped, in one line, when some pair is new
        and the scorer can't be loaded."""
        keys = {pair: json.dumps([self._scorer.model, *pair], ensure_ascii=False) for pair in shown}
        kept = {pair: score for pair, key in keys.items() if (score := self._kept.recall(key)) is not None}
        new = [pair for pair in keys if pair not in kept]
        if new:
            for pair, score in zip(new, self._scorer.scores(new), strict=True):
                self._kept.keep(keys[pair], score)
                kept[pair] = score
        self.fresh += len(new)
        self.remembered += len(keys) - len(new)
        return [kept[pair] for pair in shown]
