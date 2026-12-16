"""The Translation benchmark: the real transcripts of a spoken language's Test meetings read with no audio, a reader's
screen scored by rule and by the Quality estimator, its utterances given meaning labels once per spoken language by Opus. Its
labels are one file here, and a side's results, its Metrics among them, another."""

from voicewell.benchmark.translation.labelling import Labelling, label_meetings
from voicewell.benchmark.translation.translation_benchmark import Translation

__all__ = [
    "Labelling",
    "Translation",
    "label_meetings",
]
